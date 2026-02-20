"""
Language Preferences API - Simplified for NLLB200 Only
Manages user language settings and translation preferences with NLLB200 as the sole engine
"""

import logging
import asyncio
import datetime
from typing import Dict, List, Optional, Any
from flask import Blueprint, request, jsonify, g
from backend.api.auth import token_required
from backend.models.user import UserManager

logger = logging.getLogger(__name__)

language_bp = Blueprint('language', __name__, url_prefix='/api/language')
user_manager = UserManager()

# Initialize components with comprehensive error handling
translation_available = False
language_registry = None
translation_service = None

try:
    from ai.translation_service import LanguageRegistry, translation_service
    translation_available = True
    language_registry = LanguageRegistry()
    logger.info("Translation service components loaded successfully (NLLB200 only)")
except ImportError as e:
    logger.warning(f"Translation service not available: {e}")
    # Create fallback LanguageCode class
    class LanguageCode(str):
        ENGLISH = "en"
        # Indian Languages
        HINDI = "hi"
        BENGALI = "bn"
        TAMIL = "ta"
        TELUGU = "te"
        MARATHI = "mr"
        GUJARATI = "gu"
        KANNADA = "kn"
        MALAYALAM = "ml"
        PUNJABI = "pa"
        URDU = "ur"
        ORIYA = "or"
        ASSAMESE = "as"
        # Global Languages
        SPANISH = "es"
        FRENCH = "fr"
        GERMAN = "de"
        CHINESE = "zh"
        ARABIC = "ar"
        
        def __new__(cls, value):
            # Validate against known codes
            valid_codes = [
                "en", "hi", "bn", "ta", "te", "mr", "gu", 
                "kn", "ml", "pa", "ur", "or", "as",
                "es", "fr", "de", "zh", "ar"
            ]
            if value in valid_codes:
                return str.__new__(cls, value)
            else:
                raise ValueError(f"Invalid language code: {value}")

except Exception as e:
    logger.error(f"Failed to initialize translation components: {e}")
    translation_available = False

# Fallback language data for when translation service is unavailable
FALLBACK_LANGUAGES = {
    'indian_languages': [
        {'code': 'hi', 'name': 'Hindi', 'native_name': 'हिन्दी', 'script': 'Devanagari', 'is_indian': True},
        {'code': 'bn', 'name': 'Bengali', 'native_name': 'বাংলা', 'script': 'Bengali', 'is_indian': True},
        {'code': 'ta', 'name': 'Tamil', 'native_name': 'தமிழ்', 'script': 'Tamil', 'is_indian': True},
        {'code': 'te', 'name': 'Telugu', 'native_name': 'తెలుగు', 'script': 'Telugu', 'is_indian': True},
        {'code': 'mr', 'name': 'Marathi', 'native_name': 'मराठी', 'script': 'Devanagari', 'is_indian': True},
        {'code': 'gu', 'name': 'Gujarati', 'native_name': 'ગુજરાતી', 'script': 'Gujarati', 'is_indian': True},
        {'code': 'kn', 'name': 'Kannada', 'native_name': 'ಕನ್ನಡ', 'script': 'Kannada', 'is_indian': True},
        {'code': 'ml', 'name': 'Malayalam', 'native_name': 'മലയാളം', 'script': 'Malayalam', 'is_indian': True},
        {'code': 'pa', 'name': 'Punjabi', 'native_name': 'ਪੰਜਾਬੀ', 'script': 'Gurmukhi', 'is_indian': True},
        {'code': 'ur', 'name': 'Urdu', 'native_name': 'اردو', 'script': 'Arabic', 'is_indian': True},
        {'code': 'or', 'name': 'Oriya', 'native_name': 'ଓଡ଼ିଆ', 'script': 'Oriya', 'is_indian': True},
        {'code': 'as', 'name': 'Assamese', 'native_name': 'অসমীয়া', 'script': 'Bengali', 'is_indian': True},
    ],
    'global_languages': [
        {'code': 'es', 'name': 'Spanish', 'native_name': 'Español', 'script': 'Latin', 'is_global': True},
        {'code': 'fr', 'name': 'French', 'native_name': 'Français', 'script': 'Latin', 'is_global': True},
        {'code': 'de', 'name': 'German', 'native_name': 'Deutsch', 'script': 'Latin', 'is_global': True},
        {'code': 'zh', 'name': 'Chinese', 'native_name': '中文', 'script': 'Chinese', 'is_global': True},
        {'code': 'ar', 'name': 'Arabic', 'native_name': 'العربية', 'script': 'Arabic', 'is_global': True},
    ],
    'all_languages': [
        {'code': 'en', 'name': 'English', 'native_name': 'English', 'script': 'Latin', 'is_indian': False, 'is_global': True},
        # Indian Languages
        {'code': 'hi', 'name': 'Hindi', 'native_name': 'हिन्दी', 'script': 'Devanagari', 'is_indian': True, 'is_global': False},
        {'code': 'bn', 'name': 'Bengali', 'native_name': 'বাংলা', 'script': 'Bengali', 'is_indian': True, 'is_global': False},
        {'code': 'ta', 'name': 'Tamil', 'native_name': 'தமிழ்', 'script': 'Tamil', 'is_indian': True, 'is_global': False},
        {'code': 'te', 'name': 'Telugu', 'native_name': 'తెలుగు', 'script': 'Telugu', 'is_indian': True, 'is_global': False},
        {'code': 'mr', 'name': 'Marathi', 'native_name': 'मराठी', 'script': 'Devanagari', 'is_indian': True, 'is_global': False},
        {'code': 'gu', 'name': 'Gujarati', 'native_name': 'ગુજરાતી', 'script': 'Gujarati', 'is_indian': True, 'is_global': False},
        {'code': 'kn', 'name': 'Kannada', 'native_name': 'ಕನ್ನಡ', 'script': 'Kannada', 'is_indian': True, 'is_global': False},
        {'code': 'ml', 'name': 'Malayalam', 'native_name': 'മലയാളം', 'script': 'Malayalam', 'is_indian': True, 'is_global': False},
        {'code': 'pa', 'name': 'Punjabi', 'native_name': 'ਪੰਜਾਬੀ', 'script': 'Gurmukhi', 'is_indian': True, 'is_global': False},
        {'code': 'ur', 'name': 'Urdu', 'native_name': 'اردو', 'script': 'Arabic', 'is_indian': True, 'is_global': False},
        {'code': 'or', 'name': 'Oriya', 'native_name': 'ଓଡ଼ିଆ', 'script': 'Oriya', 'is_indian': True, 'is_global': False},
        {'code': 'as', 'name': 'Assamese', 'native_name': 'অসমীয়া', 'script': 'Bengali', 'is_indian': True, 'is_global': False},
        # Global Languages
        {'code': 'es', 'name': 'Spanish', 'native_name': 'Español', 'script': 'Latin', 'is_indian': False, 'is_global': True},
        {'code': 'fr', 'name': 'French', 'native_name': 'Français', 'script': 'Latin', 'is_indian': False, 'is_global': True},
        {'code': 'de', 'name': 'German', 'native_name': 'Deutsch', 'script': 'Latin', 'is_indian': False, 'is_global': True},
        {'code': 'zh', 'name': 'Chinese', 'native_name': '中文', 'script': 'Chinese', 'is_indian': False, 'is_global': True},
        {'code': 'ar', 'name': 'Arabic', 'native_name': 'العربية', 'script': 'Arabic', 'is_indian': False, 'is_global': True},
    ]
}

def validate_language_code(lang_code: str) -> tuple[bool, Optional[str]]:
    """
    Validate language code with comprehensive error handling
    Returns (is_valid, error_message)
    """
    if not isinstance(lang_code, str) or not lang_code.strip():
        return False, "Language code must be a non-empty string"
    
    lang_code = lang_code.strip().lower()
    
    # Validate against known supported languages
    supported_codes = [lang['code'] for lang in FALLBACK_LANGUAGES['all_languages']]
    
    if lang_code in supported_codes:
        return True, None
    else:
        return False, f"Language code '{lang_code}' is not supported. Supported codes: {supported_codes}"

def get_language_info(lang_code: str) -> Optional[Dict[str, Any]]:
    """Get language information with fallback support"""
    if not isinstance(lang_code, str):
        return None
    
    lang_code = lang_code.lower()
    
    # First try translation service if available
    if translation_available and language_registry:
        try:
            from ai.translation_service import LanguageCode as AiLanguageCode
            lang_enum = AiLanguageCode(lang_code)
            lang_info = language_registry.get_language_info(lang_enum)
            if lang_info:
                return {
                    "code": lang_info.code.value,
                    "name": lang_info.name,
                    "native_name": lang_info.native_name,
                    "is_indian": lang_info.is_indian,
                    "is_global": getattr(lang_info, 'is_global', False),
                    "script": lang_info.script,
                    "supported_models": [model.value for model in lang_info.supported_models]
                }
        except Exception as e:
            logger.debug(f"Translation service language info failed: {e}")
    
    # Fallback to static data
    for lang in FALLBACK_LANGUAGES['all_languages']:
        if lang['code'] == lang_code:
            return lang.copy()
    
    return None

async def ensure_translation_service_ready():
    """Ensure translation service is initialized with proper error handling"""
    if not translation_available or not translation_service:
        return False
        
    try:
        if not hasattr(translation_service, 'initialized') or not translation_service.initialized:
            await asyncio.wait_for(translation_service.initialize(), timeout=30)
        return True
    except asyncio.TimeoutError:
        logger.error("Translation service initialization timed out")
        return False
    except Exception as e:
        logger.error(f"Translation service initialization failed: {e}")
        return False

def run_async_safely(coro, timeout: int = 30):
    """Run async function from sync context with error handling"""
    try:
        # Try to get existing loop
        try:
            loop = asyncio.get_running_loop()
            # We're in an async context, run in thread
            import concurrent.futures
            import threading
            
            def run_in_thread():
                new_loop = asyncio.new_event_loop()
                asyncio.set_event_loop(new_loop)
                try:
                    return new_loop.run_until_complete(coro)
                finally:
                    new_loop.close()
            
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(run_in_thread)
                return future.result(timeout=timeout)
                
        except RuntimeError:
            # No running loop, create one
            return asyncio.run(coro)
            
    except Exception as e:
        logger.error(f"Async operation failed: {e}")
        return None

@language_bp.route('/preferences', methods=['GET', 'OPTIONS'])
@token_required
def get_user_language_preferences():
    """Get current user's language preferences"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        preferences = user_manager.get_user_language_preferences(current_user['username'])
        
        if not preferences:
            return jsonify({'error': 'User preferences not found'}), 404
        
        # Validate preferences and add warnings for problematic settings
        warnings = []
        
        # No specific warnings needed for NLLB200-only setup
        
        response_data = {
            'message': 'Language preferences retrieved successfully',
            'preferences': preferences,
            'username': current_user['username'],
            'translation_model': 'NLLB200',
            'timestamp': datetime.datetime.now().isoformat()
        }
        
        if warnings:
            response_data['warnings'] = warnings
        
        return jsonify(response_data), 200
        
    except Exception as e:
        logger.error(f"Error getting language preferences: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/preferences', methods=['PUT', 'OPTIONS'])
@token_required
def update_user_language_preferences():
    """Update current user's language preferences"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # Parse JSON with comprehensive error handling
        try:
            data = request.get_json()
            if not data:
                data = request.get_json(force=True)
        except Exception as e:
            return jsonify({
                'error': 'Invalid JSON format',
                'details': str(e)
            }), 400
        
        if not data or not isinstance(data, dict):
            return jsonify({'error': 'No preferences data provided'}), 400
        
        # Track changes and warnings
        changes_made = []
        warnings = []
        
        # Validate and sanitize preferred_language
        if 'preferred_language' in data:
            lang_code = data['preferred_language']
            is_valid, error_msg = validate_language_code(lang_code)
            
            if not is_valid:
                return jsonify({
                    'error': f'Invalid preferred_language: {error_msg}',
                    'provided_value': lang_code
                }), 400
            else:
                changes_made.append(f"Updated preferred_language to '{lang_code}'")
        
        # Validate and sanitize fallback_language
        if 'fallback_language' in data:
            lang_code = data['fallback_language']
            is_valid, error_msg = validate_language_code(lang_code)
            
            if not is_valid:
                return jsonify({
                    'error': f'Invalid fallback_language: {error_msg}',
                    'provided_value': lang_code
                }), 400
            else:
                changes_made.append(f"Updated fallback_language to '{lang_code}'")
        
        # Validate and sanitize indian_language_priority
        if 'indian_language_priority' in data:
            priorities = data['indian_language_priority']
            
            if not isinstance(priorities, list):
                return jsonify({'error': 'indian_language_priority must be a list'}), 400
            
            valid_priorities = []
            invalid_codes = []
            
            for lang_code in priorities:
                if not isinstance(lang_code, str):
                    continue
                    
                is_valid, error_msg = validate_language_code(lang_code)
                if is_valid:
                    valid_priorities.append(lang_code.lower())
                else:
                    invalid_codes.append(lang_code)
                    warnings.append(f"Removed invalid language code: {lang_code}")
            
            data['indian_language_priority'] = valid_priorities
            changes_made.append(f"Updated indian_language_priority with {len(valid_priorities)} valid codes")
            
            if invalid_codes:
                warnings.append(f"Removed invalid language codes: {', '.join(invalid_codes)}")
        
        # Validate other preference fields
        if 'auto_detect_input' in data:
            if not isinstance(data['auto_detect_input'], bool):
                # Try to convert string to boolean
                if isinstance(data['auto_detect_input'], str):
                    data['auto_detect_input'] = data['auto_detect_input'].lower() in ('true', '1', 'yes', 'on')
                else:
                    data['auto_detect_input'] = True  # Default fallback
                changes_made.append("Normalized auto_detect_input to boolean")
        
        if 'translation_quality_preference' in data:
            valid_qualities = ['speed', 'balanced', 'accuracy']
            if data['translation_quality_preference'] not in valid_qualities:
                data['translation_quality_preference'] = 'balanced'
                changes_made.append("Reset translation_quality_preference to 'balanced'")
                warnings.append("Invalid quality preference, using 'balanced'")
        
        # Update preferences
        try:
            success, message = user_manager.update_user_language_preferences(
                current_user['username'], data
            )
        except Exception as e:
            logger.error(f"Failed to update user preferences: {e}")
            return jsonify({
                'error': f'Failed to update preferences: {str(e)}',
                'timestamp': datetime.datetime.now().isoformat()
            }), 500
        
        if success:
            response_data = {
                'message': message,
                'updated_preferences': data,
                'changes_made': changes_made,
                'username': current_user['username'],
                'translation_model': 'NLLB200',
                'timestamp': datetime.datetime.now().isoformat()
            }
            
            if warnings:
                response_data['warnings'] = warnings
            
            return jsonify(response_data), 200
        else:
            return jsonify({
                'error': message,
                'timestamp': datetime.datetime.now().isoformat()
            }), 400
            
    except Exception as e:
        logger.error(f"Error updating language preferences: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/supported', methods=['GET', 'OPTIONS'])
def get_supported_languages():
    """Get all supported languages with detailed information"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Try to get information from translation service
        translation_info = {}
        service_status = "unavailable"
        
        if translation_available and language_registry:
            try:
                # Try to get enhanced information
                service_ready = run_async_safely(ensure_translation_service_ready(), timeout=10)
                
                if service_ready:
                    indian_languages = language_registry.get_indian_languages()
                    global_languages = language_registry.get_global_languages()
                    all_languages = list(language_registry.LANGUAGES.values())
                    
                    translation_info = {
                        'indian_languages': [
                            {
                                'code': lang.code.value,
                                'name': lang.name,
                                'native_name': lang.native_name,
                                'script': lang.script,
                                'supported_models': [model.value for model in lang.supported_models]
                            }
                            for lang in indian_languages
                        ],
                        'global_languages': [
                            {
                                'code': lang.code.value,
                                'name': lang.name,
                                'native_name': lang.native_name,
                                'script': lang.script,
                                'supported_models': [model.value for model in lang.supported_models]
                            }
                            for lang in global_languages
                        ],
                        'all_languages': [
                            {
                                'code': lang.code.value,
                                'name': lang.name,
                                'native_name': lang.native_name,
                                'is_indian': lang.is_indian,
                                'is_global': getattr(lang, 'is_global', False),
                                'script': lang.script,
                                'supported_models': [model.value for model in lang.supported_models]
                            }
                            for lang in all_languages
                        ],
                        'counts': {
                            'total_languages': len(all_languages),
                            'indian_languages': len(indian_languages),
                            'global_languages': len(global_languages)
                        }
                    }
                    service_status = "available"
                else:
                    service_status = "initialization_failed"
                    
            except Exception as e:
                logger.warning(f"Could not get enhanced translation service info: {str(e)}")
                service_status = "error"
        
        # Use fallback data if translation service not available or failed
        if service_status != "available":
            translation_info = {
                'indian_languages': FALLBACK_LANGUAGES['indian_languages'],
                'global_languages': FALLBACK_LANGUAGES['global_languages'],
                'all_languages': FALLBACK_LANGUAGES['all_languages'],
                'counts': {
                    'total_languages': len(FALLBACK_LANGUAGES['all_languages']),
                    'indian_languages': len(FALLBACK_LANGUAGES['indian_languages']),
                    'global_languages': len(FALLBACK_LANGUAGES['global_languages'])
                }
            }
        
        # Add service status and recommendations
        response_data = {
            'message': 'Supported languages retrieved successfully',
            **translation_info,
            'service_status': service_status,
            'translation_model': 'NLLB200',
            'recommended_defaults': {
                'preferred_language': 'en',
                'fallback_language': 'en',
                'indian_language_priority': ['hi', 'bn', 'ta', 'te', 'mr', 'gu', 'kn', 'ml', 'pa', 'ur'],
                'auto_detect_input': True,
                'translation_quality_preference': 'balanced'
            },
            'notes': {
                'service_level': 'full' if service_status == 'available' else 'basic',
                'translation_model': 'NLLB200 provides good support for all listed languages'
            },
            'timestamp': datetime.datetime.now().isoformat()
        }
        
        return jsonify(response_data), 200
        
    except Exception as e:
        logger.error(f"Error getting supported languages: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'fallback_languages': FALLBACK_LANGUAGES,
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/detect', methods=['POST', 'OPTIONS'])
@token_required
def detect_language():
    """Detect language of provided text"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Parse JSON with error handling
        try:
            data = request.get_json()
            if not data:
                data = request.get_json(force=True)
        except Exception as e:
            return jsonify({
                'error': 'Invalid JSON format',
                'details': str(e)
            }), 400
        
        if not data or 'text' not in data:
            return jsonify({'error': 'Text is required for language detection'}), 400
        
        text = data['text']
        
        if not isinstance(text, str):
            return jsonify({'error': 'Text must be a string'}), 400
        
        if not text.strip():
            return jsonify({'error': 'Text cannot be empty'}), 400
        
        # Attempt language detection
        detected_language = 'en'  # Default fallback
        confidence = 'low'
        detection_method = 'fallback'
        
        # Try translation service first
        if translation_available:
            try:
                service_ready = run_async_safely(ensure_translation_service_ready(), timeout=10)
                if service_ready and translation_service:
                    detected = translation_service.detect_language(text)
                    if detected and hasattr(detected, 'value'):
                        detected_language = detected.value
                        confidence = 'high'
                        detection_method = 'nllb200'
            except Exception as e:
                logger.debug(f"Translation service detection failed: {e}")
        
        # Fallback to rule-based detection
        if detection_method == 'fallback':
            import re
            
            # Enhanced rule-based detection
            if re.search(r'[\u0900-\u097F]', text):  # Devanagari script
                if re.search(r'[ठडढण]', text):  # Marathi-specific
                    detected_language = 'mr'
                else:
                    detected_language = 'hi'  # Default Devanagari to Hindi
                confidence = 'medium'
            elif re.search(r'[\u0980-\u09FF]', text):  # Bengali script
                if re.search(r'[ৰৱ]', text):  # Assamese-specific
                    detected_language = 'as'
                else:
                    detected_language = 'bn'
                confidence = 'medium'
            elif re.search(r'[\u0B80-\u0BFF]', text):  # Tamil
                detected_language = 'ta'
                confidence = 'high'
            elif re.search(r'[\u0C00-\u0C7F]', text):  # Telugu
                detected_language = 'te'
                confidence = 'high'
            elif re.search(r'[\u0C80-\u0CFF]', text):  # Kannada
                detected_language = 'kn'
                confidence = 'high'
            elif re.search(r'[\u0D00-\u0D7F]', text):  # Malayalam
                detected_language = 'ml'
                confidence = 'high'
            elif re.search(r'[\u0A80-\u0AFF]', text):  # Gujarati
                detected_language = 'gu'
                confidence = 'high'
            elif re.search(r'[\u0A00-\u0A7F]', text):  # Punjabi
                detected_language = 'pa'
                confidence = 'high'
            elif re.search(r'[\u0B00-\u0B7F]', text):  # Oriya
                detected_language = 'or'
                confidence = 'medium'
            elif re.search(r'[\u0600-\u06FF\u0750-\u077F]', text):  # Arabic/Urdu
                detected_language = 'ur'
                confidence = 'medium'
            # Global languages
            elif re.search(r'[¿¡ñáéíóúü]', text):
                detected_language = 'es'
                confidence = 'medium'
            elif re.search(r'[àâäéèêëïîôöùûüÿç]', text):
                detected_language = 'fr'
                confidence = 'medium'
            elif re.search(r'[äöüßÄÖÜ]', text):
                detected_language = 'de'
                confidence = 'medium'
            elif re.search(r'[\u4e00-\u9fff]', text):
                detected_language = 'zh'
                confidence = 'high'
            else:
                detected_language = 'en'  # Default to English
                confidence = 'low'
            
            detection_method = 'rule_based'
        
        # Get language information
        lang_info = get_language_info(detected_language) or {}
        
        response_data = {
            'message': 'Language detection completed',
            'detected_language': {
                'code': detected_language,
                'confidence': confidence,
                'detection_method': detection_method,
                **lang_info
            },
            'text_analysis': {
                'sample': text[:100] + ('...' if len(text) > 100 else ''),
                'length': len(text),
                'character_scripts': _analyze_character_scripts(text)
            },
            'service_info': {
                'translation_service_available': translation_available,
                'detection_method': detection_method,
                'translation_model': 'NLLB200'
            },
            'timestamp': datetime.datetime.now().isoformat()
        }
        
        return jsonify(response_data), 200
        
    except Exception as e:
        logger.error(f"Error in language detection: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'fallback_language': 'en',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

def _analyze_character_scripts(text: str) -> List[str]:
    """Analyze what character scripts are present in the text"""
    import re
    scripts = []
    
    if re.search(r'[a-zA-Z]', text):
        scripts.append('Latin')
    if re.search(r'[\u0900-\u097F]', text):
        scripts.append('Devanagari')
    if re.search(r'[\u0980-\u09FF]', text):
        scripts.append('Bengali')
    if re.search(r'[\u0B80-\u0BFF]', text):
        scripts.append('Tamil')
    if re.search(r'[\u0C00-\u0C7F]', text):
        scripts.append('Telugu')
    if re.search(r'[\u0C80-\u0CFF]', text):
        scripts.append('Kannada')
    if re.search(r'[\u0D00-\u0D7F]', text):
        scripts.append('Malayalam')
    if re.search(r'[\u0A80-\u0AFF]', text):
        scripts.append('Gujarati')
    if re.search(r'[\u0A00-\u0A7F]', text):
        scripts.append('Gurmukhi')
    if re.search(r'[\u0B00-\u0B7F]', text):
        scripts.append('Oriya')
    if re.search(r'[\u0600-\u06FF]', text):
        scripts.append('Arabic')
    if re.search(r'[\u4e00-\u9fff]', text):
        scripts.append('Chinese')
    
    return scripts

@language_bp.route('/validate', methods=['POST', 'OPTIONS'])
def validate_language_code_endpoint():
    """Validate if a language code is supported"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Parse JSON with error handling
        try:
            data = request.get_json()
            if not data:
                data = request.get_json(force=True)
        except Exception as e:
            return jsonify({
                'error': 'Invalid JSON format',
                'details': str(e)
            }), 400
        
        if not data or 'language_code' not in data:
            return jsonify({'error': 'language_code is required'}), 400
        
        language_code = data['language_code']
        
        if not isinstance(language_code, str):
            return jsonify({'error': 'language_code must be a string'}), 400
        
        # Validate the language code
        is_valid, error_msg = validate_language_code(language_code)
        
        if is_valid:
            lang_info = get_language_info(language_code)
            return jsonify({
                'message': 'Language code is valid and supported',
                'valid': True,
                'language_info': lang_info,
                'validation_method': 'comprehensive',
                'translation_model': 'NLLB200',
                'timestamp': datetime.datetime.now().isoformat()
            }), 200
        else:
            supported_codes = [lang['code'] for lang in FALLBACK_LANGUAGES['all_languages']]
            return jsonify({
                'message': 'Invalid language code',
                'valid': False,
                'language_code': language_code,
                'error': error_msg,
                'supported_codes': supported_codes,
                'timestamp': datetime.datetime.now().isoformat()
            }), 400
        
    except Exception as e:
        logger.error(f"Error validating language code: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/recommendations', methods=['GET', 'OPTIONS'])
@token_required
def get_language_recommendations():
    """Get personalized language recommendations for user"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        user_obj = user_manager.get_user(current_user['username'])
        
        if not user_obj:
            return jsonify({'error': 'User not found'}), 404
        
        # Get current preferences
        current_prefs = user_obj.language_preferences
        current_lang = current_prefs.get('preferred_language', 'en')
        
        # Get user's role for context
        user_role = user_obj.role.value
        
        # Generate recommendations based on user context
        recommendations = []
        
        # Recommend English if not already set
        if current_lang != 'en':
            recommendations.append({
                'language_code': 'en',
                'language_name': 'English',
                'reason': 'Recommended as fallback language for best compatibility',
                'priority': 'high',
                'confidence': 'high'
            })
        
        # Recommend popular Indian languages
        popular_indian = [
            ('hi', 'Hindi', 'हिन्दी', 'Most widely understood Indian language'),
            ('bn', 'Bengali', 'বাংলা', 'Popular East Indian language with good support'),
            ('ta', 'Tamil', 'தமிழ்', 'Well-supported South Indian language'),
            ('te', 'Telugu', 'తెలుగు', 'Major South Indian language'),
            ('mr', 'Marathi', 'मराठी', 'Well-supported Western Indian language'),
        ]
        
        for code, name, native, reason in popular_indian:
            if code != current_lang:
                recommendations.append({
                    'language_code': code,
                    'language_name': name,
                    'native_name': native,
                    'reason': reason,
                    'priority': 'medium',
                    'confidence': 'medium'
                })
        
        # Recommend global languages based on user role
        if user_role == 'Admin':
            global_languages = [
                ('es', 'Spanish', 'Español', 'Major international language'),
                ('fr', 'French', 'Français', 'International diplomatic language'),
                ('de', 'German', 'Deutsch', 'Major European business language'),
            ]
            
            for code, name, native, reason in global_languages:
                if code != current_lang:
                    recommendations.append({
                        'language_code': code,
                        'language_name': name,
                        'native_name': native,
                        'reason': reason,
                        'priority': 'low',
                        'confidence': 'medium'
                    })
        
        # Filter out duplicates and sort by priority
        seen_codes = set()
        filtered_recommendations = []
        
        priority_order = {'high': 0, 'medium': 1, 'low': 2}
        
        for rec in sorted(recommendations, key=lambda x: priority_order.get(x['priority'], 2)):
            if rec['language_code'] not in seen_codes:
                seen_codes.add(rec['language_code'])
                filtered_recommendations.append(rec)
        
        return jsonify({
            'message': 'Language recommendations generated successfully',
            'current_preferences': {
                'language': current_lang,
                'user_role': user_role,
                'all_preferences': current_prefs
            },
            'recommendations': filtered_recommendations[:10],  # Limit to top 10
            'customization_tips': [
                'Set auto_detect_input to true for automatic language detection',
                'Choose a fallback language different from your preferred language',
                'Consider Hindi (hi) as a widely supported Indian language alternative',
                'NLLB200 provides good support for all recommended languages'
            ],
            'translation_model': 'NLLB200',
            'timestamp': datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error getting language recommendations: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/stats', methods=['GET', 'OPTIONS'])
@token_required
def get_language_usage_stats():
    """Get language usage statistics (admin only)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # Check if user is admin
        if current_user['role'].value != 'Admin':
            return jsonify({'error': 'Admin access required'}), 403
        
        # Get all users and their language preferences
        try:
            all_users = user_manager.get_all_users()
        except Exception as e:
            logger.error(f"Failed to get users for stats: {e}")
            return jsonify({'error': 'Failed to retrieve user data'}), 500
        
        # Analyze language usage
        language_stats = {}
        total_users = len(all_users)
        
        for user in all_users:
            user_prefs = user.get('language_preferences', {})
            preferred_lang = user_prefs.get('preferred_language', 'en')
            
            # Track language usage
            if preferred_lang in language_stats:
                language_stats[preferred_lang] += 1
            else:
                language_stats[preferred_lang] = 1
        
        # Calculate detailed statistics
        detailed_stats = []
        for lang_code, count in language_stats.items():
            lang_info = get_language_info(lang_code)
            lang_name = lang_info.get('name', lang_code) if lang_info else lang_code
            native_name = lang_info.get('native_name', lang_code) if lang_info else lang_code
            is_indian = lang_info.get('is_indian', False) if lang_info else lang_code != 'en'
            is_global = lang_info.get('is_global', False) if lang_info else lang_code == 'en'
            
            detailed_stats.append({
                'language_code': lang_code,
                'language_name': lang_name,
                'native_name': native_name,
                'is_indian': is_indian,
                'is_global': is_global,
                'user_count': count,
                'percentage': round((count / total_users) * 100, 2) if total_users > 0 else 0,
                'support_level': 'full'
            })
        
        # Sort by usage count
        detailed_stats.sort(key=lambda x: x['user_count'], reverse=True)
        
        # Calculate summary statistics
        indian_language_users = sum(1 for user in all_users 
                                  if user.get('language_preferences', {}).get('preferred_language') in 
                                  [lang['code'] for lang in FALLBACK_LANGUAGES['indian_languages']])
        
        global_language_users = sum(1 for user in all_users 
                                  if user.get('language_preferences', {}).get('preferred_language') in 
                                  [lang['code'] for lang in FALLBACK_LANGUAGES['global_languages']])
        
        return jsonify({
            'message': 'Language usage statistics retrieved successfully',
            'summary': {
                'total_users': total_users,
                'unique_languages_used': len(language_stats),
                'most_popular_language': detailed_stats[0]['language_code'] if detailed_stats else None,
                'indian_language_users': indian_language_users,
                'global_language_users': global_language_users,
                'english_users': language_stats.get('en', 0),
                'multilingual_adoption_rate': round((total_users - language_stats.get('en', 0)) / total_users * 100, 2) if total_users > 0 else 0
            },
            'language_distribution': detailed_stats,
            'trends': {
                'english_dominance': language_stats.get('en', 0) / total_users * 100 if total_users > 0 else 0,
                'indian_language_diversity': len([lang for lang in language_stats.keys() if lang in [l['code'] for l in FALLBACK_LANGUAGES['indian_languages']]]),
                'global_language_adoption': len([lang for lang in language_stats.keys() if lang in [l['code'] for l in FALLBACK_LANGUAGES['global_languages']]]),
                'support_coverage': 100.0  # All languages have full NLLB200 support
            },
            'translation_model': 'NLLB200',
            'model_capabilities': {
                'indian_languages_supported': len(FALLBACK_LANGUAGES['indian_languages']),
                'global_languages_supported': len(FALLBACK_LANGUAGES['global_languages']),
                'total_languages_supported': len(FALLBACK_LANGUAGES['all_languages'])
            },
            'timestamp': datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error getting language usage stats: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@language_bp.route('/health', methods=['GET', 'OPTIONS'])
def language_service_health():
    """Comprehensive health check for language service"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Check language registry
        registry_status = "ok" if language_registry else "unavailable"
        supported_languages = len(language_registry.LANGUAGES) if language_registry else len(FALLBACK_LANGUAGES['all_languages'])
        indian_languages = len(language_registry.get_indian_languages()) if language_registry else len(FALLBACK_LANGUAGES['indian_languages'])
        global_languages = len(language_registry.get_global_languages()) if language_registry else len(FALLBACK_LANGUAGES['global_languages'])
        
        # Check translation service
        translation_status = "not_initialized"
        translation_models = []
        
        if translation_available:
            try:
                service_ready = run_async_safely(ensure_translation_service_ready(), timeout=5)
                if service_ready:
                    translation_status = "ok"
                    translation_models = ["NLLB-200"]
                else:
                    translation_status = "initialization_failed"
            except Exception as e:
                translation_status = f"error: {str(e)[:100]}"
        else:
            translation_status = "unavailable"
        
        # Determine overall status
        if registry_status == "ok" and translation_status == "ok":
            overall_status = "ok"
        elif registry_status == "ok" or translation_status != "unavailable":
            overall_status = "degraded"
        else:
            overall_status = "limited"
        
        return jsonify({
            'status': overall_status,
            'service': 'language_preferences',
            'timestamp': datetime.datetime.now().isoformat(),
            'components': {
                'language_registry': registry_status,
                'translation_service': translation_status,
                'user_preferences': 'ok',
                'fallback_support': 'ok'
            },
            'capabilities': {
                'total_languages': supported_languages,
                'indian_languages': indian_languages,
                'global_languages': global_languages,
                'translation_models': translation_models,
                'language_detection': translation_status == "ok",
                'user_preferences': True,
                'validation': True,
                'recommendations': True,
                'statistics': True
            },
            'translation_model': 'NLLB200',
            'model_info': {
                'primary_model': 'NLLB-200',
                'fallback_model': None,
                'model_status': translation_status
            },
            'service_levels': {
                'full': translation_status == "ok",
                'basic': overall_status != "ok",
                'fallback_available': True
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Language service health check failed: {e}")
        return jsonify({
            'status': 'error',
            'service': 'language_preferences',
            'error': str(e),
            'timestamp': datetime.datetime.now().isoformat(),
            'fallback_available': True
        }), 500