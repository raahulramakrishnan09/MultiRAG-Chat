#  MultiRAG-Chat

A powerful, enterprise-ready chatbot API that enables intelligent conversations about uploaded documents with support for multiple languages. Built with Flask, LangChain, Groq LLM, and NLLB-200 translation.

##  Table of Contents

- [Features](#features)
- [Technology Stack](#technology-stack)
- [System Requirements](#system-requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Project Structure](#project-structure)
- [Translation Support](#translation-support)
- [Security Features](#security-features)
- [Deployment](#deployment)

##  Features

### Core Capabilities
-  **Document Processing**: Upload and process PDF documents with intelligent chunking
-  **Context-Aware Chat**: Ask questions about your documents with conversational context
-  **Role-Based Access Control**: Admin, Manager, and Employee roles with granular permissions
-  **Multilingual Support**: 17+ languages including English, Hindi, Spanish, French, German, Chinese, Arabic, and 12 Indian languages
-  **Document Confidentiality**: Three-tier security (Low, Medium, High) for sensitive documents
-  **Session Management**: Multiple chat sessions per user with persistent history
-  **Real-Time Translation**: Automatic language detection and translation using NLLB-200

### Advanced Features
-  **Fast Inference**: Powered by Groq's LLaMA-3.3-70B model for lightning-fast responses
-  **Semantic Search**: HuggingFace embeddings with ChromaDB vector database
-  **JWT Authentication**: Secure token-based authentication with encryption
-  **CORS Support**: Configure allowed origins for web applications
-  **Intelligent Retrieval**: Context-aware document retrieval for accurate answers
-  **Language Preferences**: Per-session language settings and automatic detection

##  Technology Stack

### Backend Framework
- **Flask 3.0+**: Web application framework
- **Flask-CORS**: Cross-origin resource sharing
- **PyJWT**: JSON Web Token authentication
- **Cryptography**: Token encryption and security

### AI & NLP
- **Groq API**: LLaMA-3.3-70B for fast LLM inference
- **LangChain 0.2+**: AI application framework with Runnable patterns
- **HuggingFace**: Sentence transformers for embeddings
- **NLLB-200**: Facebook's multilingual translation model (200+ languages)
- **ChromaDB**: Vector database for semantic search
- **langdetect**: Automatic language detection

### Document Processing
- **PyPDF2/pypdf**: PDF text extraction
- **NLTK**: Natural language processing
- **sentence-transformers**: Text embeddings

### Performance & Optimization
- **torch**: Deep learning framework
- **accelerate**: Model optimization
- **psutil**: System monitoring
- **diskcache**: Caching layer

##  System Requirements

### Minimum Requirements
- **Python**: 3.8 or higher
- **RAM**: 5GB minimum (8GB recommended)
- **Disk Space**: 5GB for models and dependencies
- **OS**: Linux, macOS, or Windows
- **Internet**: Required for Groq API and model downloads

### API Keys Required
- **Groq API Key**: Sign up at [console.groq.com](https://console.groq.com/keys)

##  Installation

### 1. Clone the Repository
```bash
git clone https://github.com/yourusername/multilingual-chatbot-api.git
cd multilingual-chatbot-api
```

### 2. Create Virtual Environment
```bash
# Using venv
python -m venv venv

# Activate on Linux/macOS
source venv/bin/activate

# Activate on Windows
venv\Scripts\activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 5. Set Up Environment Variables
```bash
# Copy the example environment file
cp _env .env

# Edit .env with your configuration
nano .env  # or use your preferred editor
```

### 6. Initialize Data Directories
```bash
# Create necessary directories
mkdir -p data/users
mkdir -p documents
mkdir -p chroma_db
```

### 7. Run the Application
```bash
python app.py
```

The API will be available at `http://localhost:8000`

##  Configuration

### Environment Variables

Create a `.env` file in the root directory with the following variables:

```env
# === REQUIRED: API Keys ===
GROQ_API_KEY=your_groq_api_key_here

# === APPLICATION SETTINGS ===
ENVIRONMENT=development  # development, testing, or production
SECRET_KEY=your_secret_key_here  # Generate with: python -c "import secrets; print(secrets.token_hex(32))"
HOST=0.0.0.0
PORT=8000

# === AI MODEL CONFIGURATION ===
LLM_MODEL=llama-3.3-70b-versatile
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
LLM_TEMPERATURE=0.7
CHUNK_SIZE=1000
CHUNK_OVERLAP=200
RETRIEVER_K=4

# === TRANSLATION SETTINGS ===
ENABLE_TRANSLATION=true
ENABLE_NLLB200=true
ENABLE_MULTILINGUAL_CHAT=true
DEFAULT_LANGUAGE=en
FALLBACK_LANGUAGE=en
TRANSLATION_QUALITY_PREFERENCE=balanced

# === SECURITY SETTINGS ===
JWT_EXPIRATION_HOURS=24
JWT_ALGORITHM=HS256
MAX_CONTENT_LENGTH=16777216  # 16MB

# === CORS SETTINGS ===
ALLOWED_ORIGINS=http://localhost:3000,https://yourdomain.com
```

### Confidentiality Levels & Role Permissions

| Role | Low | Medium | High |
|------|-----|--------|------|
| **Employee** | ✅ | ❌ | ❌ |
| **Manager** | ✅ | ✅ | ❌ |
| **Admin** | ✅ | ✅ | ✅ |


##  Project Structure

```
Project/
├── config/
│   ├── __init__.py
│   └── settings.py                 # Centralized configuration
├── backend/
│   ├── __init__.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── auth.py                 # Authentication endpoints
│   │   ├── documents.py            # Document management
│   │   ├── sessions.py             # Session management
│   │   ├── chat.py                 # Chat endpoints
│   │   ├── language.py             # Translation endpoints
│   │   └── dropdown.py             # Dropdown/utility endpoints
│   └── models/
│       ├── __init__.py
│       ├── user.py                 # User model and management
│       └── session.py              # Session model
├── ai/
│   ├── __init__.py
│   ├── chatbot.py                  # Main chatbot service
│   ├── document_manager.py         # Document processing
│   ├── translation_service.py      # Translation service
│   └── chains/
│       ├── __init__.py
│       └── qa_chain.py             # QA chain with LangChain 1.0
├── data/
│   ├── document_metadata.json      # Document metadata
│   └── users/                      # User data directory
│       └── {username}/             # Per-user directory
│           ├── user_info.json      # User profile
│           └── sessions/           # User's chat sessions
│               └── *.json
├── documents/                      # PDF storage
├── chroma_db/                      # Vector database
├── app.py                          # Main Flask application
├── requirements.txt                # Python dependencies
├── .env                            # Environment configuration
└── README.md                       # This file
```

##  Translation Support

### Supported Languages

#### Global Languages
- **Spanish** (es)
- **French** (fr)
- **German** (de)
- **Chinese** (zh)
- **Arabic** (ar)

#### Indian Languages
- **Hindi** (hi)
- **Bengali** (bn)
- **Gujarati** (gu)
- **Marathi** (mr)
- **Tamil** (ta)
- **Telugu** (te)
- **Kannada** (kn)
- **Malayalam** (ml)
- **Urdu** (ur)

### Translation Features

- **Automatic Language Detection**: Detects input language automatically
- **Quality Preferences**: Speed, Balanced, or Accuracy modes
- **Fallback Handling**: Graceful degradation on translation failures
- **Session Language Tracking**: Per-session language preferences
- **Real-Time Translation**: Translate questions and answers on-the-fly
- **NLLB-200 Model**: Facebook's state-of-the-art multilingual model

### Translation Workflow

1. User sends message in any supported language
2. System detects language (if auto-detect enabled)
3. Translates question to English for document search
4. Retrieves relevant document chunks
5. Generates answer in English
6. Translates answer to user's preferred language
7. Returns translated response with confidence scores

##  Security Features

### Authentication & Authorization
- **JWT Tokens**: Encrypted token-based authentication
- **Role-Based Access**: Three-tier role system (Admin, Manager, Employee)
- **Token Encryption**: Fernet symmetric encryption for tokens
- **Token Expiration**: 24-hour token lifetime with refresh capability
- **Password Hashing**: Secure password storage with SHA-256

### Document Security
- **Confidentiality Levels**: Low, Medium, High classification
- **Access Control**: Users can only access documents matching their role
- **Ownership Tracking**: All documents tagged with uploader information
- **File Validation**: PDF-only uploads with secure filename handling

### API Security
- **CORS Protection**: Configurable allowed origins
- **Request Validation**: Input sanitization and validation
- **Error Handling**: No sensitive information in error messages
- **Rate Limiting**: (Recommended to add in production)


##  Deployment

### Production Checklist

- Set `ENVIRONMENT=production` in `.env`
- Generate strong `SECRET_KEY`
- Configure `ALLOWED_ORIGINS` for your domain
- Set up database backups
- Enable logging and monitoring
- Configure rate limiting
- Set resource limits (RAM, CPU)
- Test translation models load correctly


### Cloud Deployment (GCP/AWS/Azure)

See `_env` file for cloud-specific environment variables:
- `GCP_EXTERNAL_IP`: For GCP deployment
- `CUSTOM_DOMAIN`: Your production domain
- `ALLOWED_ORIGINS`: Whitelist your frontend URLs


##  Acknowledgments

- **Groq** for lightning-fast LLM inference
- **Meta AI** for NLLB-200 translation model
- **LangChain** for the AI application framework
- **HuggingFace** for embeddings and model hosting
- **ChromaDB** for vector database

##  Version History

v2.0.0: Now Multilingual!
  - Chat with documents in 17+ languages
  - Automatic language detection for seamless experience
  - Ask questions in any language, get answers in the same language or desired language
  - Improved document understanding across language barriers
  - Faster response times with optimized multilingual pipeline

---