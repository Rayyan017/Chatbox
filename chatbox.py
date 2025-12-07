import streamlit as st
import google.generativeai as genai
import sqlite3
import json
import re
from datetime import datetime
from PIL import Image

# Optional libraries for reading files
try:
    import PyPDF2
    import docx
    deps_installed = True
except ImportError:
    deps_installed = False

# ---------------------------
# 1. PAGE CONFIG & SESSION
# ---------------------------
st.set_page_config(page_title="SmartBot Ultimate", page_icon="🧠", layout="wide")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "chat_id" not in st.session_state:
    st.session_state.chat_id = None
if "uploaded_file" not in st.session_state:
    st.session_state.uploaded_file = None
if "pdf_context" not in st.session_state:
    st.session_state.pdf_context = ""

if not deps_installed:
    st.error("⚠️ Missing libraries! Run: `pip install PyPDF2 python-docx`")

# ---------------------------
# 2. DATABASE FUNCTIONS
# ---------------------------
def init_db():
    conn = sqlite3.connect('chat_history.db', check_same_thread=False)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS chats
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  title TEXT,
                  history TEXT,
                  created_at DATETIME)''')
    conn.commit()
    conn.close()

def save_chat(chat_id, messages):
    if not messages: return chat_id
    first_msg = next((m['content'] for m in messages if m['role'] == 'user'), "New Chat")
    if isinstance(first_msg, tuple): first_msg = first_msg[0]
    title = (first_msg[:30] + '..') if len(first_msg) > 30 else first_msg

    serializable_msgs = []
    for m in messages:
        content = m['content']
        if isinstance(content, tuple):
            if isinstance(content[1], Image.Image):
                content = f"[Image Uploaded] {content[0]}"
            else:
                content = content[0]
        serializable_msgs.append({"role": m['role'], "content": content})

    history_json = json.dumps(serializable_msgs)
    conn = sqlite3.connect('chat_history.db', check_same_thread=False)
    c = conn.cursor()
    if chat_id:
        c.execute("UPDATE chats SET history = ?, title = ? WHERE id = ?", (history_json, title, chat_id))
    else:
        c.execute("INSERT INTO chats (title, history, created_at) VALUES (?, ?, ?)", (title, history_json, datetime.now()))
        chat_id = c.lastrowid
    conn.commit()
    conn.close()
    return chat_id

def load_chat(chat_id):
    conn = sqlite3.connect('chat_history.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT history FROM chats WHERE id = ?", (chat_id,))
    row = c.fetchone()
    conn.close()
    return json.loads(row[0]) if row else []

def get_recent_chats():
    conn = sqlite3.connect('chat_history.db', check_same_thread=False)
    c = conn.cursor()
    c.execute("SELECT id, title FROM chats ORDER BY id DESC LIMIT 10")
    data = c.fetchall()
    conn.close()
    return data

init_db()

# ---------------------------
# 3. HELPER FUNCTIONS
# ---------------------------
def extract_pdf_text(uploaded_file):
    try:
        reader = PyPDF2.PdfReader(uploaded_file)
        text = ""
        for page in reader.pages:
            text += page.extract_text()
        return text
    except Exception as e:
        return f"Error reading PDF: {e}"

def extract_docx_text(uploaded_file):
    try:
        doc = docx.Document(uploaded_file)
        text = "\n".join([p.text for p in doc.paragraphs])
        return text
    except Exception as e:
        return f"Error reading DOCX: {e}"

def extract_txt_text(uploaded_file):
    try:
        return str(uploaded_file.read(), "utf-8")
    except Exception as e:
        return f"Error reading TXT: {e}"

def extract_code_for_chart(text):
    match = re.search(r'```json\n(.*?)\n```', text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except:
            return None
    return None

# ---------------------------
# 4. SIDEBAR SETTINGS
# ---------------------------
with st.sidebar:
    st.header("⚙️ Configuration")
    api_key = st.text_input("Google API Key", type="password")
    
    persona = st.selectbox("Bot Persona", 
        ["Friendly Assistant", "Professional Coder", "Strict Teacher", "Data Analyst"])
    
    st.subheader("🛠️ Tools")
    use_web_search = st.toggle("Enable Web Search 🌐", value=False)
    
    st.caption("Chat with Document")
    file_upload = st.file_uploader("Upload File (PDF, DOCX, TXT, Image)", 
                                   type=['pdf','docx','txt','jpg','png','jpeg'])
    
    if file_upload:
        fname = file_upload.name
        file_display = None
        if fname.endswith(".pdf"):
            file_text = extract_pdf_text(file_upload)
        elif fname.endswith(".docx"):
            file_text = extract_docx_text(file_upload)
        elif fname.endswith(".txt"):
            file_text = extract_txt_text(file_upload)
        elif fname.lower().endswith(("jpg","jpeg","png")):
            file_display = Image.open(file_upload)
            file_text = file_display
        else:
            file_text = f"[File Uploaded] {fname}"
        
        st.session_state.uploaded_file = (fname, file_text, file_display)
        st.success(f"{fname} uploaded!")

    st.divider()
    
    st.subheader("History")
    if st.button("➕ New Chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.chat_id = None
        st.session_state.uploaded_file = None
        st.rerun()
        
    for c_id, c_title in get_recent_chats():
        if st.button(f"💬 {c_title}", key=c_id):
            st.session_state.messages = load_chat(c_id)
            st.session_state.chat_id = c_id
            st.rerun()

# ---------------------------
# 5. MAIN CHAT LOGIC
# ---------------------------
st.title("⚡ SmartBot Ultimate")
st.caption("Powered by Google Gemini 2.5 Flash • Auto-Model Switching")

# Display Messages
for msg in st.session_state.messages:
    role = msg['role']
    content = msg['content']
    with st.chat_message(role):
        if isinstance(content, tuple):
            if isinstance(content[1], Image.Image):
                st.image(content[1], width=200)
                st.markdown(content[0])
        else:
            st.markdown(content)

# Input Area
user_input = st.chat_input("Ask anything...")

if user_input:
    if not api_key:
        st.error("Please enter a Google API Key in the sidebar.")
    else:
        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-2.5-flash")
        
        # Build system prompt
        system_prompt = f"You are a {persona}."
        if st.session_state.uploaded_file:
            fname, file_content, file_display = st.session_state.uploaded_file
            if isinstance(file_content, Image.Image):
                system_prompt += f"\n\nImage uploaded: {fname}"
            else:
                system_prompt += f"\n\nFILE CONTENT ({fname}):\n{str(file_content)[:30000]}"

        final_prompt = f"{system_prompt}\n\nUSER QUERY: {user_input}"

        # Display User
        st.chat_message("user").markdown(user_input)
        st.session_state.messages.append({"role": "user", "content": user_input})

        # Prepare chat history
        chat_history = []
        for m in st.session_state.messages[:-1]:
            if isinstance(m['content'], str):
                role_type = "user" if m['role']=="user" else "model"
                chat_history.append({"role": role_type, "parts":[m['content']]})

        # Send to Gemini
        try:
            chat = model.start_chat(history=chat_history)
            response = chat.send_message(final_prompt)
            response_text = response.text

            # Check for charts
            chart_data = extract_code_for_chart(response_text)
            if chart_data:
                st.bar_chart(chart_data)

            # Display assistant response
            st.chat_message("assistant").markdown(response_text)
            st.session_state.messages.append({"role":"assistant","content":response_text})

            # Save chat
            st.session_state.chat_id = save_chat(st.session_state.chat_id, st.session_state.messages)

            # Clear uploaded file after use
            st.session_state.uploaded_file = None

        except Exception as e:
            st.error(f"❌ System Error: {str(e)}")
