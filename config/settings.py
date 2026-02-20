import os
import logging
from pathlib import Path
from enum import Enum
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

class Environment(str, Enum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    PRODUCTION = "production"

class UserRole(str, Enum):
    ADMIN = "Admin"
    AI_TEAM = "AI Team"
    BACKEND_TEAM = "Backend Team"

class ConfidentialityLevel(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"

class Settings:
    """Enhanced configuration management with reorganized storage structure"""
    
    def __init__(self):
        try:
            self._load_environment()
            self.environment = Environment(os.getenv('ENVIRONMENT', Environment.DEVELOPMENT))
            self._load_config()
        except Exception as e:
            logger.error(f"Settings initialization failed: {str(e)}")
            raise
    
    def _load_environment(self):
        """Load environment variables from .env file"""
        project_root = Path(__file__).parent.parent.absolute()
        env_path = project_root / '.env'
        
        if env_path.exists():
            load_dotenv(env_path)
            logger.info(f"Loaded environment variables from {env_path}")
        else:
            logger.warning(f"No .env file found at {env_path}")
        
        groq_api_key = os.getenv('GROQ_API_KEY')
        if not groq_api_key or not groq_api_key.strip():
            raise ValueError(
                "GROQ_API_KEY is required but not found in environment variables.\n"
                "Please create a .env file in the project root with:\n"
                "GROQ_API_KEY=your_groq_api_key_here"
            )
        
        logger.info("GROQ_API_KEY successfully loaded from environment")
    
    def _load_config(self):
        """Load configuration with new storage structure"""
        # Base paths
        self.BASE_DIR = Path(__file__).parent.parent.absolute()
        self.DATA_DIR = self.BASE_DIR / "data"
        self.USERS_BASE_DIR = self.DATA_DIR / "users"  # New: Base directory for all user data
        self.DOCUMENTS_DIR = self.BASE_DIR / "documents"
        self.CHROMA_DIR = self.BASE_DIR / "chroma_db"
        
        # Ensure directories exist
        for dir_path in [self.DATA_DIR, self.USERS_BASE_DIR, self.DOCUMENTS_DIR, self.CHROMA_DIR]:
            try:
                dir_path.mkdir(exist_ok=True, parents=True)
            except Exception as e:
                logger.error(f"Failed to create directory {dir_path}: {str(e)}")
                raise
        
        # API Configuration
        self.GROQ_API_KEY = os.getenv('GROQ_API_KEY')
        if not self.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY environment variable is required")
        
        # Flask Configuration
        self.SECRET_KEY = self._get_secret_key()
        self.MAX_CONTENT_LENGTH = int(os.getenv('MAX_CONTENT_LENGTH', 16 * 1024 * 1024))
        
        # Production-specific session configuration
        self.SESSION_COOKIE_SECURE = self.environment == Environment.PRODUCTION
        self.SESSION_COOKIE_HTTPONLY = True
        self.SESSION_COOKIE_SAMESITE = 'None' if self.environment == Environment.PRODUCTION else 'Lax'
        self.SESSION_COOKIE_DOMAIN = os.getenv('SESSION_COOKIE_DOMAIN')
        self.PERMANENT_SESSION_LIFETIME = int(os.getenv('SESSION_LIFETIME', 3600))
        
        # Server Configuration
        self.HOST = os.getenv('HOST', '0.0.0.0')
        self.PORT = int(os.getenv('PORT', 8000))
        self.DEBUG = self.environment == Environment.DEVELOPMENT
        
        # CORS Configuration
        self.ALLOWED_ORIGINS = self._get_allowed_origins()
        
        # AI Configuration
        self.EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', "sentence-transformers/all-MiniLM-L6-v2")
        self.LLM_MODEL = os.getenv('LLM_MODEL', "llama-3.3-70b-versatile")
        self.LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', 0.7))
        self.RETRIEVER_K = int(os.getenv('RETRIEVER_K', 4))
        self.CHUNK_SIZE = int(os.getenv('CHUNK_SIZE', 1000))
        self.CHUNK_OVERLAP = int(os.getenv('CHUNK_OVERLAP', 200))
        
        # Database Configuration - Updated paths
        self.DOCUMENTS_DB = self.DATA_DIR / "document_metadata.json"
        # Note: Individual user data now stored in data/users/{username}/user_info.json
        
        # JWT Configuration
        self.JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', self.SECRET_KEY)
        self.JWT_EXPIRATION_HOURS = int(os.getenv('JWT_EXPIRATION_HOURS', 24))
        self.JWT_ALGORITHM = os.getenv('JWT_ALGORITHM', 'HS256')
        
        # Translation and Multilingual Configuration
        self.ENABLE_TRANSLATION = self._get_bool_env('ENABLE_TRANSLATION', True)
        self.ENABLE_NLLB200 = self._get_bool_env('ENABLE_NLLB200', True)
        self.ENABLE_MULTILINGUAL_CHAT = self._get_bool_env('ENABLE_MULTILINGUAL_CHAT', True)
        
        # Translation Service Configuration
        self.LANGUAGE_DETECTION_CONFIDENCE_THRESHOLD = float(os.getenv('LANGUAGE_DETECTION_CONFIDENCE_THRESHOLD', 0.7))
        self.TRANSLATION_QUALITY_PREFERENCE = os.getenv('TRANSLATION_QUALITY_PREFERENCE', 'balanced')
        self.TRANSLATION_MAX_LENGTH = int(os.getenv('TRANSLATION_MAX_LENGTH', 5000))
        
        # Language Settings
        self.DEFAULT_LANGUAGE = os.getenv('DEFAULT_LANGUAGE', 'en')
        self.FALLBACK_LANGUAGE = os.getenv('FALLBACK_LANGUAGE', 'en')
        self.TRANSLATION_CACHE_SIZE = int(os.getenv('TRANSLATION_CACHE_SIZE', 1000))
        self.TRANSLATION_TIMEOUT = int(os.getenv('TRANSLATION_TIMEOUT', 60))
        
        # Translation Model Priority
        self.TRANSLATION_MODEL_PRIORITY = ['nllb200']
        self.TRANSLATION_FALLBACK_ENABLED = self._get_bool_env('TRANSLATION_FALLBACK_ENABLED', True)
        self.TRANSLATION_GRACEFUL_DEGRADATION = self._get_bool_env('TRANSLATION_GRACEFUL_DEGRADATION', True)
        
        # Indian Languages Configuration
        self.SUPPORTED_INDIAN_LANGUAGES = [
            'hi', 'bn', 'ta', 'te', 'mr', 'gu', 'kn', 'ml', 'pa', 'ur', 'or', 'as'
        ]
        
        # Language Detection Settings
        self.ENABLE_LANGUAGE_DETECTION = self._get_bool_env('ENABLE_LANGUAGE_DETECTION', True)
        self.LANGUAGE_DETECTION_MIN_LENGTH = int(os.getenv('LANGUAGE_DETECTION_MIN_LENGTH', 10))
        self.LANGUAGE_DETECTION_FALLBACK_TO_ENGLISH = self._get_bool_env('LANGUAGE_DETECTION_FALLBACK_TO_ENGLISH', True)
        
        # Performance and Resource Management
        self.TRANSLATION_CONCURRENT_REQUESTS = int(os.getenv('TRANSLATION_CONCURRENT_REQUESTS', 3))
        self.MODEL_LOADING_TIMEOUT = int(os.getenv('MODEL_LOADING_TIMEOUT', 300))
        self.MEMORY_OPTIMIZATION_ENABLED = self._get_bool_env('MEMORY_OPTIMIZATION_ENABLED', True)
        self.PARALLEL_MODEL_LOADING = self._get_bool_env('PARALLEL_MODEL_LOADING', False)
        self.MAX_LOADING_WORKERS = int(os.getenv('MAX_LOADING_WORKERS', 2))
        
        # Error Handling and Logging
        self.TRANSLATION_ERROR_LOGGING = self._get_bool_env('TRANSLATION_ERROR_LOGGING', True)
        self.TRANSLATION_PERFORMANCE_LOGGING = self._get_bool_env('TRANSLATION_PERFORMANCE_LOGGING', True)
        self.TRANSLATION_DEBUG_MODE = self._get_bool_env('TRANSLATION_DEBUG_MODE', self.environment == Environment.DEVELOPMENT)
        self.TRANSLATION_FAIL_FAST = self._get_bool_env('TRANSLATION_FAIL_FAST', False)
        self.MEMORY_CHECK_ENABLED = self._get_bool_env('MEMORY_CHECK_ENABLED', True)
        
        # User Experience Settings
        self.AUTO_DETECT_USER_LANGUAGE = self._get_bool_env('AUTO_DETECT_USER_LANGUAGE', True)
        self.PRESERVE_ORIGINAL_ON_TRANSLATION_FAILURE = self._get_bool_env('PRESERVE_ORIGINAL_ON_TRANSLATION_FAILURE', True)
        self.SHOW_TRANSLATION_CONFIDENCE = self._get_bool_env('SHOW_TRANSLATION_CONFIDENCE', True)
        
        # Model Configuration
        self.NLLB200_DEVICE = os.getenv('NLLB200_DEVICE', 'auto')
        self.MODEL_PRECISION = os.getenv('MODEL_PRECISION', 'float16')
    
    def _get_bool_env(self, key: str, default: bool = False) -> bool:
        """Get boolean environment variable"""
        value = os.getenv(key)
        if value is None:
            return default
        return value.lower() in ('true', '1', 'yes', 'on', 'enabled')
    
    def _get_secret_key(self) -> str:
        """Get secret key from environment"""
        secret_key = os.getenv('SECRET_KEY')
        
        if secret_key:
            return secret_key
        
        if self.environment == Environment.DEVELOPMENT:
            import secrets
            generated_key = secrets.token_hex(32)
            logger.warning(f"Generated new SECRET_KEY for development: {generated_key}")
            return generated_key
        else:
            logger.error("SECRET_KEY must be set in production environment")
            raise ValueError("SECRET_KEY environment variable is required in production")
    
    def _get_allowed_origins(self):
        """Get allowed origins based on environment"""
        origins = []
        
        if self.environment == Environment.DEVELOPMENT:
            origins.extend([
                "http://localhost:3000", "http://127.0.0.1:3000",
                "http://localhost:8080", "http://127.0.0.1:8080",
                "http://localhost:5173", "http://127.0.0.1:5173",
                "http://localhost:4200", "http://127.0.0.1:4200",
                "https://localhost:3000", "https://127.0.0.1:3000",
                "http://localhost:5000", "http://127.0.0.1:5000",
                "http://localhost:8000", "http://127.0.0.1:8000",
                "http://192.168.0.191:8000","http://192.168.0.191:3000", 
                "http://192.168.0.118:8000", "http://192.168.0.118:3000"

            ])
        
        env_origins = os.getenv('ALLOWED_ORIGINS', '')
        if env_origins:
            parsed_origins = [origin.strip() for origin in env_origins.split(',') if origin.strip()]
            origins.extend(parsed_origins)
        
        gcp_external_ip = os.getenv('GCP_EXTERNAL_IP')
        if gcp_external_ip:
            gcp_port = os.getenv('PORT', '8000')
            origins.extend([
                f"http://{gcp_external_ip}:{gcp_port}",
                f"https://{gcp_external_ip}:{gcp_port}",
                f"http://{gcp_external_ip}",
                f"https://{gcp_external_ip}"
            ])
        
        custom_domain = os.getenv('CUSTOM_DOMAIN')
        if custom_domain:
            origins.extend([
                f"http://{custom_domain}",
                f"https://{custom_domain}"
            ])
        
        return list(dict.fromkeys(origins))
    
    def validate(self):
        """Validation for production deployment"""
        errors = []
        warnings = []
        
        if not self.GROQ_API_KEY:
            errors.append("GROQ_API_KEY not found in environment variables")
        
        # Check if directories are accessible
        for dir_name, dir_path in [
            ('DATA_DIR', self.DATA_DIR),
            ('USERS_BASE_DIR', self.USERS_BASE_DIR),
            ('DOCUMENTS_DIR', self.DOCUMENTS_DIR),
            ('CHROMA_DIR', self.CHROMA_DIR)
        ]:
            if not dir_path.exists():
                errors.append(f"{dir_name} does not exist: {dir_path}")
            elif not os.access(dir_path, os.W_OK):
                errors.append(f"{dir_name} is not writable: {dir_path}")
        
        if self.environment == Environment.PRODUCTION:
            if self.DEBUG:
                warnings.append("DEBUG should be False in production")
            
            if not os.getenv('SECRET_KEY'):
                errors.append("SECRET_KEY environment variable should be explicitly set in production")
            
            if not os.getenv('ALLOWED_ORIGINS'):
                warnings.append("ALLOWED_ORIGINS environment variable should be set in production")
        
        for warning in warnings:
            logger.warning(f"Configuration warning: {warning}")
        
        return errors
    
    def get_user_directory(self, username: str) -> Path:
        """Get the directory path for a specific user"""
        user_dir = self.USERS_BASE_DIR / username
        user_dir.mkdir(exist_ok=True, parents=True)
        return user_dir
    
    def get_user_sessions_directory(self, username: str) -> Path:
        """Get the sessions directory for a specific user"""
        sessions_dir = self.get_user_directory(username) / "sessions"
        sessions_dir.mkdir(exist_ok=True, parents=True)
        return sessions_dir
    
    def get_user_info_path(self, username: str) -> Path:
        """Get the user info file path for a specific user"""
        return self.get_user_directory(username) / "user_info.json"
    
    def get_flask_config(self):
        """Get Flask configuration dictionary"""
        return {
            'SECRET_KEY': self.SECRET_KEY,
            'MAX_CONTENT_LENGTH': self.MAX_CONTENT_LENGTH,
            'SESSION_COOKIE_SECURE': self.SESSION_COOKIE_SECURE,
            'SESSION_COOKIE_HTTPONLY': self.SESSION_COOKIE_HTTPONLY,
            'SESSION_COOKIE_SAMESITE': self.SESSION_COOKIE_SAMESITE,
            'SESSION_COOKIE_DOMAIN': self.SESSION_COOKIE_DOMAIN,
            'PERMANENT_SESSION_LIFETIME': self.PERMANENT_SESSION_LIFETIME,
            'JSON_SORT_KEYS': False,
            'JSONIFY_PRETTYPRINT_REGULAR': self.DEBUG,
        }
    
    def print_config_summary(self):
        """Print configuration summary"""
        print(f"\n=== Configuration Summary - Groq with NLLB200 ===")
        print(f"Environment: {self.environment.value}")
        print(f"Debug Mode: {self.DEBUG}")
        print(f"Host: {self.HOST}")
        print(f"Port: {self.PORT}")
        print(f"Groq API Key: {'✓ Configured' if self.GROQ_API_KEY else '✗ Missing'}")
        print(f"Allowed Origins: {len(self.ALLOWED_ORIGINS)} configured")
        print(f"LLM Model: {self.LLM_MODEL}")
        print(f"Embedding Model: {self.EMBEDDING_MODEL}")
        print(f"Chunk Size: {self.CHUNK_SIZE}")
        print(f"Retriever K: {self.RETRIEVER_K}")
        
        # Translation status
        print(f"\nTranslation Configuration:")
        print(f"Translation Enabled: {'✓' if self.ENABLE_TRANSLATION else '✗'}")
        print(f"NLLB-200: {'✓' if self.ENABLE_NLLB200 else '✗'} (Device: {self.NLLB200_DEVICE})")
        print(f"Multilingual Chat: {'✓' if self.ENABLE_MULTILINGUAL_CHAT else '✗'}")
        print(f"Language Detection: {'✓' if self.ENABLE_LANGUAGE_DETECTION else '✗'}")
        print(f"Default Language: {self.DEFAULT_LANGUAGE}")
        print(f"Quality Preference: {self.TRANSLATION_QUALITY_PREFERENCE}")
        
        # Supported languages
        print(f"\nSupported Indian Languages ({len(self.SUPPORTED_INDIAN_LANGUAGES)}):")
        lang_names = {
            'hi': 'Hindi', 'bn': 'Bengali', 'ta': 'Tamil', 'te': 'Telugu',
            'mr': 'Marathi', 'gu': 'Gujarati', 'kn': 'Kannada', 'ml': 'Malayalam',
            'pa': 'Punjabi', 'ur': 'Urdu', 'or': 'Oriya', 'as': 'Assamese'
        }
        for lang_code in self.SUPPORTED_INDIAN_LANGUAGES:
            lang_name = lang_names.get(lang_code, lang_code.upper())
            print(f"  {lang_code}: {lang_name}")
        
        # Performance settings
        print(f"\nPerformance & Resource Management:")
        print(f"Concurrent Requests: {self.TRANSLATION_CONCURRENT_REQUESTS}")
        print(f"Model Loading Timeout: {self.MODEL_LOADING_TIMEOUT}s")
        print(f"Translation Timeout: {self.TRANSLATION_TIMEOUT}s")
        print(f"Cache Size: {self.TRANSLATION_CACHE_SIZE}")
        print(f"Memory Optimization: {'✓' if self.MEMORY_OPTIMIZATION_ENABLED else '✗'}")
        print(f"Model Precision: {self.MODEL_PRECISION}")
        
        # Storage structure
        print(f"\nStorage Structure (NEW):")
        print(f"  Data Directory: {self.DATA_DIR}")
        print(f"  Users Base Directory: {self.USERS_BASE_DIR}")
        print(f"  Documents Directory: {self.DOCUMENTS_DIR}")
        print(f"  ChromaDB Directory: {self.CHROMA_DIR}")
        
        # Check directory status
        directories = [
            ('Data', self.DATA_DIR),
            ('Users Base', self.USERS_BASE_DIR),
            ('Documents', self.DOCUMENTS_DIR),
            ('ChromaDB', self.CHROMA_DIR)
        ]
        
        print(f"\nDirectory Status:")
        for name, path in directories:
            exists = path.exists()
            writable = os.access(path, os.W_OK) if exists else False
            status = "✓" if exists and writable else "✗"
            print(f"  {name}: {status} {path}")
        
        print(f"\nStorage Organization:")
        print(f"  User data: data/users/{{username}}/user_info.json")
        print(f"  User sessions: data/users/{{username}}/sessions/*.json")
        print(f"  Documents metadata: data/document_metadata.json")
        print("=" * 60)

# Global settings instance
try:
    settings = Settings()
except Exception as e:
    logger.error(f"Failed to initialize settings: {str(e)}")
    raise