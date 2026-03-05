# 🤖 VonBot

A privacy-focused Telegram bot powered by local LLMs via Ollama. VonBot brings AI assistance directly to your Telegram while keeping all data local and private.

![Python](https://img.shields.io/badge/python-3.10+-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)
![Status](https://img.shields.io/badge/status-active-success.svg)

## ✨ Features

### 🧠 **AI Capabilities**
- **Code Generation**: Write code in any language with `/write` command
- **Natural Conversations**: Chat naturally without slash commands
- **Vision Support**: Analyze images with vision-capable models
- **Multi-Model Support**: Switch between different Ollama models on the fly
- **Kali Linux Specialist**: Expert in security audits, command generation, and pentesting tool explanation (Nmap, Metasploit, etc.)

### 💻 **System Support**
- **Multi-OS Compatible**: Fully supports **Windows (10/11)** and **Linux (Kali/Ubuntu)**
- **Adaptive Execution**: Intelligent command handling for both Bash and CMD/PowerShell
- **Native controls**: Cross-platform system volume and media controls
- **Flexible Pathing**: Automatically handles user home directories and document folders across platforms

### 🛠️ **Productivity Tools**
- **File Operations**: Read and write files
- **Web Search**: Search the web with DuckDuckGo
- **Screenshot Capture**: Take screenshots remotely
- **Clipboard Access**: Read system clipboard
- **PDF Generation**: Create PDFs from web content
- **YouTube Music**: Play music through YouTube

### 🔒 **Privacy & Security**
- **100% Local**: All processing happens on your machine
- **No Cloud Dependencies**: Uses local Ollama, no external AI APIs
- **Secure Access**: Restricted to authorized users only
- **Input Validation**: Prevents path traversal and injection attacks
- **Persistent Storage**: SQLite database for conversation history
- **Multi-User Support**: Isolated sessions for concurrent users

## 📋 Prerequisites

- **Python 3.10+**
- **Ollama** installed and running ([Download](https://ollama.ai))
- **Telegram Bot Token** from [@BotFather](https://t.me/botfather)
- **VS Code** (optional, for code editing features)

## 🚀 Quick Start

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/vonbot.git
cd vonbot
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment
Copy the example environment file and fill in your details:
```bash
cp .env.example .env
```
Edit `.env` and add your **TELEGRAM_BOT_TOKEN** and **ALLOWED_USER_IDS**.

### 4. Start Ollama
```bash
ollama serve
```

### 5. Pull a Model
```bash
ollama pull phi3:mini
# or
ollama pull llama3.2
```

### 6. Run VonBot
```bash
python src/main.py
```

### 7. Run CLI Mode (Optional)
If you prefer to chat directly in your terminal without using Telegram:
```bash
python src/main.py --cli
```
> **Tip:** In CLI mode, you can type `!command` (e.g., `!ls`) to execute system commands directly!

## 📖 Usage
