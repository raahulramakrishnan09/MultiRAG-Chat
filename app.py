import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning)
warnings.filterwarnings("ignore", category=FutureWarning)
import os
import logging
from flask import Flask, jsonify, request, make_response
from flask_cors import CORS
from langchain_community.embeddings import HuggingFaceEmbeddings
from config.settings import settings
from backend.models.user import UserManager
from backend.api.auth import auth_bp, init_token_manager
from backend.api.documents import documents_bp
from backend.api.sessions import sessions_bp
from backend.api.chat import chat_bp
from backend.api.dropdown import dropdown_bp
from backend.api.language import language_bp

logging.basicConfig(level=logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.ERROR)
logging.getLogger("chromadb").setLevel(logging.ERROR)
logging.getLogger("langchain").setLevel(logging.WARNING)
logging.getLogger("huggingface_hub").setLevel(logging.WARNING)


# Import the language blueprint properly
try:
    from backend.api.language import language_bp
    language_bp_available = True
except ImportError as e:
    logging.warning(f"Language blueprint not available: {e}")
    language_bp_available = False

# Configure logging
logging.basicConfig(
    level=logging.INFO if settings.environment.value == 'production' else logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def get_allowed_origins():
    """Get allowed origins based on environment with enhanced GCP frontend support"""
    origins = []
    
    # Always include localhost for development/testing
    origins.extend([
        'http://localhost:3000',
        'http://127.0.0.1:3000',
        'https://localhost:3000',
    ])
    
    # Development origins
    if settings.environment.value == 'development':
        origins.extend([
            "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8080",
            "http://127.0.0.1:8080",
            "http://localhost:5173",
            "http://192.168.0.137:5173",
            "http://192.168.0.191:8000",
            "http://192.168.0.191:3000",
            "http://10.248.157.101:5173",
            "http://127.0.0.1:5173",
            "http://192.168.0.118:8000", "http://192.168.0.118:3000"
        ])
    
    # Production origins from environment variable
    env_origins = os.getenv('ALLOWED_ORIGINS', '')
    if env_origins:
        parsed_origins = [origin.strip() for origin in env_origins.split(',') if origin.strip()]
        origins.extend(parsed_origins)
        logger.info(f"Added {len(parsed_origins)} origins from ALLOWED_ORIGINS environment variable")
    
    # GCP specific origins - ENHANCED with frontend port support
    gcp_external_ip = os.getenv('GCP_EXTERNAL_IP', '20.220.168.230')
    gcp_backend_port = os.getenv('PORT', '8000')
    gcp_frontend_port = os.getenv('GCP_FRONTEND_PORT', '3000')
    
    gcp_origins = [
        # Backend ports
        f"http://{gcp_external_ip}:{gcp_backend_port}",
        f"https://{gcp_external_ip}:{gcp_backend_port}",
        
        # Frontend ports - FIXED: Added port 3000 support
        f"http://{gcp_external_ip}:{gcp_frontend_port}",
        f"https://{gcp_external_ip}:{gcp_frontend_port}",
        
        # Standard ports (80/443)
        f"http://{gcp_external_ip}",
        f"https://{gcp_external_ip}"
    ]
    origins.extend(gcp_origins)
    logger.info(f"Added GCP origins for IP {gcp_external_ip} (Backend: {gcp_backend_port}, Frontend: {gcp_frontend_port})")
    
    # Custom domain
    custom_domain = os.getenv('CUSTOM_DOMAIN')
    if custom_domain:
        origins.extend([
            f"http://{custom_domain}",
            f"https://{custom_domain}",
            f"http://{custom_domain}:3000",
            f"https://{custom_domain}:3000",
             "http://localhost:3000",
            "http://127.0.0.1:3000",
            "http://localhost:8000",
            "http://127.0.0.1:8080",
            "http://127.0.0.1:8000",
            "http://localhost:5173",
            "http://192.168.0.137:3000",
            "http://192.168.0.191:8000",
            "http://192.168.0.191:3000",
            "http://10.248.157.101:3000",
            "http://127.0.0.1:3000"
        ])
        logger.info(f"Added custom domain origins for {custom_domain}")
    
    # Remove duplicates while preserving order
    unique_origins = list(dict.fromkeys(origins))
    logger.info(f"Configured CORS origins: {unique_origins}")
    return unique_origins

def create_app():
    """Application factory with JWT token authentication and Groq integration"""
    app = Flask(__name__)
    
    # Configure Flask - Enhanced for JWT token authentication
    app.config.update({
        'SECRET_KEY': settings.SECRET_KEY,
        'MAX_CONTENT_LENGTH': settings.MAX_CONTENT_LENGTH,
        'JSON_SORT_KEYS': False,  # Preserve JSON key order
        'JSONIFY_PRETTYPRINT_REGULAR': True,  # Pretty print JSON in development
    })
    
    # Initialize JWT token manager
    try:
        init_token_manager(app)
        logger.info("JWT token manager initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize JWT token manager: {str(e)}")
        raise
    
    # Get allowed origins
    allowed_origins = get_allowed_origins()
    
    # Configure CORS for token-based authentication
    cors_config = {
        'origins': allowed_origins,
        'methods': ["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        'allow_headers': [
            "Content-Type", 
            "Authorization",  # Critical for JWT tokens
            "X-Requested-With",
            "Accept",
            "Origin",
            "Access-Control-Request-Method",
            "Access-Control-Request-Headers",
            "Cache-Control"
        ],
        'supports_credentials': False,  # Not needed for token auth
        'expose_headers': ['Content-Range', 'X-Content-Range', 'X-Total-Count'],
        'max_age': 86400  # 24 hours
    }
    
    try:
        CORS(app, **cors_config)
        logger.info("CORS configured for JWT token authentication")
    except Exception as e:
        logger.error(f"Failed to configure CORS: {str(e)}")
        raise
    
    # Enhanced CORS handling for token authentication
    @app.after_request
    def after_request(response):
        origin = request.headers.get('Origin')
        
        if origin in allowed_origins:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Accept, Origin, Cache-Control'
            response.headers['Access-Control-Max-Age'] = '86400'
            
            if settings.environment.value == 'development':
                logger.debug(f"CORS headers added for origin: {origin}")
        elif origin:
            logger.warning(f"CORS request denied for origin: {origin}")
        
        # Security headers for production
        if settings.environment.value == 'production':
            response.headers['X-Content-Type-Options'] = 'nosniff'
            response.headers['X-Frame-Options'] = 'DENY'
            response.headers['X-XSS-Protection'] = '1; mode=block'
            response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        return response
    
    # Enhanced preflight handling
    @app.before_request
    def handle_preflight():
        if request.method == "OPTIONS":
            response = make_response()
            origin = request.headers.get('Origin')
            
            logger.debug(f"Preflight request from origin: {origin}")
            
            if origin in allowed_origins:
                response.headers['Access-Control-Allow-Origin'] = origin
                response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
                response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, X-Requested-With, Accept, Origin, Cache-Control'
                response.headers['Access-Control-Max-Age'] = '86400'
                logger.debug(f"Preflight approved for origin: {origin}")
            else:
                logger.warning(f"Preflight denied for origin: {origin}")
                # Still return 200 for OPTIONS but without CORS headers
            
            return response
    
    # Register blueprints with enhanced error handling
    blueprints = [
        (auth_bp, "Authentication"),
        (documents_bp, "Documents"),
        (sessions_bp, "Sessions"),
        (chat_bp, "Chat"),
        (dropdown_bp, "Dropdown")
    ]
    
    # Add language blueprint conditionally
    if language_bp_available:
        blueprints.append((language_bp, "Language"))
    
    for blueprint, name in blueprints:
        try:
            app.register_blueprint(blueprint)
            logger.info(f"{name} blueprint registered successfully")
        except Exception as e:
            logger.error(f"Failed to register {name} blueprint: {str(e)}")
            raise
    
    # Root endpoint with enhanced information for Groq integration
    @app.route('/', methods=['GET', 'OPTIONS'])
    def root():
        """Root endpoint showing available API endpoints with Groq integration"""
        if request.method == 'OPTIONS':
            return jsonify({}), 200
            
        endpoint_info = {
            "message": "Session-Aware Multilingual Chatbot API Server with Groq and JWT Authentication",
            "version": "4.0.1",
            "status": "running",
            "environment": settings.environment.value,
            "ai_integration": {
                "llm_provider": "Groq",
                "llm_model": settings.LLM_MODEL,
                "embedding_provider": "HuggingFace",
                "embedding_model": settings.EMBEDDING_MODEL,
                "translation_engine": "NLLB200"
            },
            "authentication": "JWT Token-based",
            "cors_configuration": {
                "enabled": True,
                "gcp_frontend_support": True,
                "gcp_external_ip": os.getenv('GCP_EXTERNAL_IP', '20.220.168.230'),
                "gcp_frontend_port": os.getenv('GCP_FRONTEND_PORT', '3000'),
                "gcp_backend_port": os.getenv('PORT', '8000'),
                "total_origins": len(allowed_origins)
            },
            "language_behavior": {
                "new_features": "Session-aware language adaptation with fast Groq responses",
                "input_detection": "Automatic language detection for each message",
                "response_strategy": "Always respond in the same language as user input",
                "session_tracking": "Tracks language evolution within conversations",
                "language_switching": "Seamless automatic adaptation when user switches languages",
                "ai_speed": "Optimized with Groq for fast inference"
            },
            "endpoints": {
                "health": "GET /api/health",
                "auth": {
                    "register": "POST /api/users/register",
                    "login": "POST /api/users/login (returns encrypted JWT token)",
                    "logout": "POST /api/users/logout",
                    "info": "GET /api/users/info (requires Authorization header)",
                    "refresh": "POST /api/users/refresh-token",
                    "admin": {
                        "all_users": "GET /api/users/all-users (admin)",
                        "lookup": "GET /api/users/lookup-by-login-id/<login_id> (admin)"
                    }
                },
                "documents": {
                    "upload": "POST /api/documents/upload (requires Authorization header)",
                    "list": "GET /api/documents/list (requires Authorization header)",
                    "health": "GET /api/documents/health"
                },
                "sessions": {
                    "list": "GET /api/sessions (requires Authorization header, includes language info)",
                    "get": "GET /api/sessions/<id> (requires Authorization header, includes language metadata)",
                    "delete": "DELETE /api/sessions/<id> (requires Authorization header)",
                    "create": "POST /api/sessions/create (requires Authorization header, supports initial_language)",
                    "rename": "PUT /api/sessions/<id>/rename (requires Authorization header)",
                    "language_summary": "GET /api/sessions/<id>/language-summary (detailed language analytics)",
                    "health": "GET /api/sessions/health"
                },
                "chat": {
                    "send": "POST /api/chat/send (session-aware multilingual with Groq, auto-detects input language)",
                    "languages": "GET /api/chat/languages (includes language behavior info)",
                    "suggestions": "GET /api/chat/suggestions?session_id=<id> (adapts to session language)",
                    "translate": "POST /api/chat/translate (supports 'auto' source language detection)",
                    "detect-language": "POST /api/chat/detect-language (enhanced detection used by system)",
                    "session-language": "GET/PUT /api/chat/session-language/<id> (manage session language)",
                    "health": "GET /api/chat/health"
                },
                "dropdown": {
                    "roles": "GET /api/dropdown/roles",
                    "confidentiality_levels": "GET /api/dropdown/confidentiality-levels",
                    "user_confidentiality": "GET /api/dropdown/user-allowed-confidentiality (requires Authorization header)",
                    "role_permissions": "GET /api/dropdown/role-permissions",
                    "language_preferences": "GET /api/dropdown/language-preferences (grouped by Global/Indian)",
                    "health": "GET /api/dropdown/health"
                }
            }
        }
        
        # Add language endpoints if available
        if language_bp_available:
            endpoint_info["endpoints"]["language"] = {
                "preferences": "GET/PUT /api/language/preferences (requires Authorization header)",
                "supported": "GET /api/language/supported",
                "detect": "POST /api/language/detect (requires Authorization header)",
                "validate": "POST /api/language/validate",
                "recommendations": "GET /api/language/recommendations (requires Authorization header)",
                "stats": "GET /api/language/stats (admin only, language usage analytics)",
                "health": "GET /api/language/health"
            }
        
        endpoint_info["documentation"] = {
            "authentication": "Use POST /api/users/login to get encrypted JWT token",
            "authorization": "Include 'Authorization: Bearer <encrypted_token>' header in protected requests",
            "file_upload": "Upload PDF files via POST /api/documents/upload with token",
            "cors_notes": {
                "gcp_frontend": f"Frontend accessible at http://{os.getenv('GCP_EXTERNAL_IP', '20.220.168.230')}:3000",
                "gcp_backend": f"Backend accessible at http://{os.getenv('GCP_EXTERNAL_IP', '20.220.168.230')}:8000",
                "custom_origins": "Set ALLOWED_ORIGINS env var for additional origins"
            },
            "groq_integration": {
                "fast_responses": "Groq LLaMA provides sub-second AI response times",
                "model_used": settings.LLM_MODEL,
                "api_efficiency": "Groq handles LLM inference, reducing local compute requirements",
                "cost_effective": "Pay-per-use model with competitive pricing"
            },
            "embedding_system": {
                "provider": "HuggingFace",
                "model": settings.EMBEDDING_MODEL,
                "local_processing": "Embeddings generated locally for privacy",
                "cpu_optimized": "Runs efficiently on CPU without GPU requirements"
            },
            "multilingual_chat": {
                "new_behavior": "System automatically detects input language and responds in same language",
                "session_awareness": "Each session tracks language preferences and switches",
                "automatic_detection": "No need to specify language - system detects each message automatically",
                "language_switching": "Switch languages anytime in conversation - system adapts immediately",
                "supported_languages": "Full support for Indian languages (hi,bn,ta,te,mr,gu,kn,ml,pa,ur,or,as) and global languages (es,fr,de,zh,ar)",
                "ai_integration": "Fast multilingual responses powered by Groq LLaMA"
            },
            "translation_engine": "NLLB200 supports all Indian and major global languages with automatic language matching",
            "language_grouping": "Languages grouped into Global (es,fr,de,zh,ar) and Indian (hi,bn,gu,mr,ta,te,kn,ml,pa,or,as,ur)",
            "sessions": "Manage chat sessions via /api/sessions endpoints with language tracking",
            "dropdowns": "Get dropdown options, language preferences now grouped by category",
            "admin": "Admin-only endpoints require admin role token",
            "cors": "CORS enabled for JWT token authentication with GCP frontend support",
            "token_encryption": "JWT tokens are encrypted for secure transmission"
        }
        
        endpoint_info["new_features_v4_1"] = {
            "cors_fix": "Added explicit support for GCP frontend port 3000",
            "gcp_configuration": "Enhanced GCP origins with frontend and backend port separation",
            "groq_integration": "Ultra-fast AI responses with Groq LLaMA models",
            "huggingface_embeddings": "Local, privacy-focused document embeddings",
            "optimized_performance": "Reduced latency and improved response times",
            "cost_efficient": "Groq API reduces infrastructure costs vs local LLM hosting",
            "env_configuration": ".env file as single source of truth for all configuration",
            "improved_startup": "Enhanced startup validation and error reporting",
            "session_language_tracking": "Each session remembers and adapts to user's language preferences",
            "automatic_input_detection": "Every message is automatically detected for language",
            "same_language_responses": "System always responds in the exact same language as user input",
            "seamless_language_switching": "Users can switch languages mid-conversation without configuration",
            "language_analytics": "Detailed language usage statistics and session language evolution tracking",
            "enhanced_suggestions": "Conversation suggestions adapt to current session language",
            "multilingual_session_management": "Session endpoints include comprehensive language information"
        }
        
        return jsonify(endpoint_info), 200

    # Enhanced health check with Groq integration information
    @app.route('/api/health', methods=['GET', 'OPTIONS'])
    def health_check():
        """Comprehensive health check endpoint with Groq and language features"""
        if request.method == 'OPTIONS':
            return jsonify({}), 200
            
        try:
            validation_errors = settings.validate()
            
            # Test database connectivity
            user_manager = UserManager()
            db_status = "ok"
            try:
                # Try to load users to test database connectivity
                users_data = user_manager._load_users()
                db_status = "ok"
            except Exception as e:
                db_status = f"warning: {str(e)[:100]}"
            
            # Test Groq AI service
            ai_status = "ok"
            groq_status = "unknown"
            translation_status = "unknown"
            language_detection_status = "unknown"
            session_language_tracking_status = "ok"
            embedding_status = "unknown"
            
            try:
                if settings.GROQ_API_KEY:
                    from ai.chatbot import MultilingualChatbotService
                    chatbot_service = MultilingualChatbotService()
                    ai_status = "ok"
                    groq_status = "ok"
                    
                    # Test HuggingFace embeddings
                    try:
                        
                        embeddings = HuggingFaceEmbeddings(model_name=settings.EMBEDDING_MODEL)
                        embedding_status = "ok"
                    except Exception as e:
                        embedding_status = f"error: {str(e)[:50]}"
                    
                    # Test translation service (NLLB200 only)
                    if language_bp_available:
                        try:
                            lang_info = chatbot_service.get_supported_languages()
                            if 'error' not in lang_info:
                                translation_status = "ok"
                                # Test language detection
                                test_detection = chatbot_service.detect_language("Hello world")
                                if test_detection.get('service_available') or test_detection.get('detection_method'):
                                    language_detection_status = "ok"
                                else:
                                    language_detection_status = "limited"
                            else:
                                translation_status = f"limited: {lang_info.get('error', 'unknown error')[:100]}"
                                language_detection_status = "fallback"
                        except Exception as te:
                            translation_status = f"error: {str(te)[:100]}"
                            language_detection_status = "fallback"
                    else:
                        translation_status = "unavailable: language blueprint not loaded"
                        language_detection_status = "unavailable"
                        
                    # Test session language tracking
                    try:
                        from backend.models.session import SessionManager
                        session_mgr = SessionManager()
                        session_language_tracking_status = "ok"
                    except Exception as e:
                        session_language_tracking_status = f"error: {str(e)[:50]}"
                        
                else:
                    ai_status = "warning: GROQ_API_KEY not configured"
                    groq_status = "not_configured"
            except Exception as e:
                ai_status = f"error: {str(e)[:100]}"
                groq_status = "error"
            
            health_data = {
                'status': 'error' if validation_errors else 'ok',
                'timestamp': '2024-12-19T12:00:00Z',
                'environment': settings.environment.value,
                'authentication_type': 'JWT Token-based',
                'ai_integration': {
                    'llm_provider': 'Groq',
                    'llm_model': settings.LLM_MODEL,
                    'llm_status': groq_status,
                    'embedding_provider': 'HuggingFace',
                    'embedding_model': settings.EMBEDDING_MODEL,
                    'embedding_status': embedding_status,
                    'translation_engine': 'NLLB200',
                    'translation_status': translation_status
                },
                'version': '4.0.1 - Fixed CORS for GCP Frontend (Port 3000)',
                'cors_enabled': True,
                'cors_configuration': {
                    'total_origins': len(allowed_origins),
                    'gcp_frontend_enabled': True,
                    'gcp_external_ip': os.getenv('GCP_EXTERNAL_IP', '20.220.168.230'),
                    'gcp_frontend_port': os.getenv('GCP_FRONTEND_PORT', '3000'),
                    'gcp_backend_port': os.getenv('PORT', '8000')
                },
                'database_status': db_status,
                'ai_service_status': ai_status,
                'groq_llm_status': groq_status,
                'embedding_service_status': embedding_status,
                'translation_service_status': translation_status,
                'language_detection_status': language_detection_status,
                'session_language_tracking_status': session_language_tracking_status,
                'blueprints_registered': {
                    'auth': True,
                    'documents': True,
                    'sessions': True,
                    'chat': True,
                    'dropdown': True,
                    'language': language_bp_available
                },
                'language_features': {
                    'automatic_input_detection': language_detection_status == "ok",
                    'same_language_responses': translation_status == "ok",
                    'session_language_tracking': session_language_tracking_status == "ok",
                    'seamless_language_switching': translation_status == "ok" and language_detection_status == "ok",
                    'multilingual_session_analytics': session_language_tracking_status == "ok",
                    'fast_ai_responses': groq_status == "ok",
                    'language_behavior': {
                        'input_strategy': 'Automatic detection per message',
                        'response_strategy': 'Always match input language with fast Groq responses',
                        'session_adaptation': 'Track and remember language preferences',
                        'switching_support': 'Seamless mid-conversation language changes',
                        'ai_optimization': 'Groq provides sub-second response times'
                    }
                },
                'configuration': {
                    'groq_api_configured': bool(settings.GROQ_API_KEY),
                    'secret_key_configured': bool(settings.SECRET_KEY),
                    'env_file_loading': True,
                    'translation_enabled': settings.ENABLE_TRANSLATION,
                    'nllb200_enabled': settings.ENABLE_NLLB200,
                    'multilingual_chat_enabled': settings.ENABLE_MULTILINGUAL_CHAT,
                    'jwt_token_manager_initialized': True
                }
            }
            
            if validation_errors:
                health_data.update({
                    'message': 'Configuration errors detected',
                    'errors': validation_errors
                })
                return jsonify(health_data), 500
            else:
                health_data['message'] = 'API is running with Groq integration, GCP frontend support, session-aware multilingual, JWT authentication, and NLLB200 translation'
                return jsonify(health_data), 200
                
        except Exception as e:
            logger.error(f"Health check failed: {str(e)}")
            return jsonify({
                'status': 'error',
                'message': 'Health check failed',
                'error': str(e),
                'timestamp': '2024-12-19T12:00:00Z'
            }), 500
    
    # Enhanced error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        logger.warning(f"404 error: {request.url} not found")
        return jsonify({
            'error': 'Endpoint not found',
            'requested_url': request.url,
            'method': request.method,
            'available_endpoints': 'See GET / for available endpoints',
            'note': 'Version 4.0.1 includes fixed CORS for GCP frontend port 3000'
        }), 404

    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"500 error: {str(error)}")
        return jsonify({
            'error': 'Internal server error',
            'message': 'An unexpected error occurred. Please try again.',
            'timestamp': '2024-12-19T12:00:00Z'
        }), 500

    @app.errorhandler(401)
    def unauthorized_error(error):
        logger.warning(f"401 error: Unauthorized access attempt from {request.remote_addr}")
        return jsonify({
            'error': 'Unauthorized',
            'message': 'Please provide valid JWT token in Authorization header'
        }), 401
    
    @app.errorhandler(400)
    def bad_request_error(error):
        logger.warning(f"400 error: Bad request - {str(error)}")
        return jsonify({
            'error': 'Bad request',
            'message': 'The request could not be understood by the server.'
        }), 400
    
    @app.errorhandler(403)
    def forbidden_error(error):
        logger.warning(f"403 error: Forbidden access attempt")
        return jsonify({
            'error': 'Forbidden',
            'message': 'You do not have permission to access this resource.'
        }), 403

    @app.errorhandler(413)
    def request_entity_too_large(error):
        logger.warning(f"413 error: File too large")
        return jsonify({
            'error': 'File too large',
            'message': f'Maximum file size is {settings.MAX_CONTENT_LENGTH / (1024*1024):.0f}MB'
        }), 413
    
    # Request logging for debugging
    if settings.environment.value != 'production':
        @app.before_request
        def log_request_info():
            if request.endpoint not in ['health_check', 'root']:
                auth_header = request.headers.get('Authorization', 'None')
                # Don't log the actual token value, just whether it exists
                auth_status = 'Present' if auth_header and auth_header != 'None' and 'Bearer' in auth_header else 'Missing'
                logger.debug(f"{request.method} {request.url} - Origin: {request.headers.get('Origin', 'None')} - Auth: {auth_status} - IP: {request.remote_addr}")
    
    return app

# Create app instance
app = create_app()

# Startup validation
validation_errors = settings.validate()
init_error = validation_errors[0] if validation_errors else None

if __name__ == '__main__':
    if init_error:
        logger.error(f"Error initializing application: {init_error}")
        print(f"Error initializing application: {init_error}")
        print("Please check your configuration")
        if "GROQ_API_KEY" in init_error:
            print("Example: Add GROQ_API_KEY=your-api-key-here to your .env file")
        exit(1)
    else:
        logger.info("Flask API application starting with Groq integration and session-aware multilingual support...")

        # Render-compatible port configuration
        # First try to get PORT from environment (Render sets this automatically)
        # If not found, fall back to settings.PORT from .env file
        # Default to 10000 if neither is available (Render's default)
        port = int(os.environ.get("PORT", settings.PORT if hasattr(settings, 'PORT') else 10000))
        host = os.environ.get("HOST", settings.HOST if hasattr(settings, 'HOST') else "0.0.0.0")

        print("Starting Flask API application with Groq Integration...")
        print("=" * 70)
        print(" VERSION 4.0.1: GROQ INTEGRATION + RENDER DEPLOYMENT READY")
        print("=" * 70)
        print("Authentication: JWT Token-based (no cookies)")
        print("LLM Provider: Groq")
        print(f"LLM Model: {settings.LLM_MODEL}")
        print("Embedding Provider: HuggingFace")
        print(f"Embedding Model: {settings.EMBEDDING_MODEL}")
        print("Translation Engine: NLLB200")
        print("Configuration: .env file")
        print(" NEW in v4.0.1:")
        print("  ✅ RENDER DEPLOYMENT: Uses PORT environment variable")
        print("  ✅ CORS support for GCP frontend port 3000")
        print(f"  ✅ GCP External IP: 20.220.168.230:3000 (frontend)")
        print(f"  ✅ Dynamic Backend Port: {port}")
        print("  • Ultra-fast AI responses with Groq LLaMA")
        print("  • Local HuggingFace embeddings for privacy")
        print("  • .env as single source of truth")
        print("  • Enhanced startup validation")
        print("  • Automatic language detection for every message")
        print("  • Always respond in the same language as user input")
        print("  • Session-level language tracking and adaptation")
        print("  • Seamless language switching within conversations")
        print("  • Enhanced language analytics and session insights")
        print("CORS configuration:")

        allowed_origins = get_allowed_origins()

        # Highlight GCP origins
        print(" GCP Origins (FIXED):")
        gcp_ip = os.getenv('GCP_EXTERNAL_IP', '20.220.168.230')
        for origin in allowed_origins:
            if gcp_ip in origin:
                if ':3000' in origin:
                    print(f"   ✅ {origin} (FRONTEND - FIXED)")
                elif str(port) in origin or ':8000' in origin:
                    print(f"   ✅ {origin} (BACKEND)")
                else:
                    print(f"   ✅ {origin}")

        print(" Other Origins:")
        for origin in allowed_origins[:10]:
            if gcp_ip not in origin:
                print(f"   - {origin}")
        if len(allowed_origins) > 10:
            other_count = len([o for o in allowed_origins if gcp_ip not in o])
            print(f"   ... and {other_count} more origins")

        print(f"Environment: {settings.environment.value}")
        print(" Language Support:")
        print("  • Indian Languages: hi, bn, ta, te, mr, gu, kn, ml, pa, ur, or, as")
        print("  • Global Languages: es, fr, de, zh, ar")
        print("  • Automatic Detection: All supported languages")
        print("  • Response Matching: 100% input language matching")
        print("  • AI Speed: Optimized with Groq for sub-second responses")
        print(f"Server starting on http://{host}:{port}")
        print(f"  → Deployment Platform: {'Render' if os.environ.get('RENDER') else 'Local/GCP'}")
        print(f"  → Port Source: {'Render ENV' if 'PORT' in os.environ else '.env file'}")

        if settings.environment.value == 'production':
            print("Running in PRODUCTION mode with Groq integration")

        print("=" * 70)

        app.run(
            debug=settings.DEBUG,
            host=host,
            port=port,
            threaded=True
        )