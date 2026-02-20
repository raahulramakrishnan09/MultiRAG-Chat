import datetime
import logging
import json
from flask import Blueprint, request, jsonify, g
from backend.api.auth import token_required
from backend.models.session import SessionManager

# Configure logging for debugging
logger = logging.getLogger(__name__)

chat_bp = Blueprint('chat', __name__, url_prefix='/api/chat')
session_manager = SessionManager()

def detect_message_language(message: str, chatbot_service) -> str:
    """Detect the language of a message with fallback"""
    try:
        # Use the chatbot service's language detection if available
        if hasattr(chatbot_service, 'translation_available') and chatbot_service.translation_available:
            detection_result = chatbot_service.detect_language(message)
            if detection_result.get('service_available') and detection_result.get('detected_language'):
                detected_lang = detection_result['detected_language']
                logger.info(f"Detected language: {detected_lang}")
                return detected_lang
    except Exception as e:
        logger.debug(f"Language detection failed: {e}")
    
    # Simple fallback detection using character patterns
    import re
    
    # Check for common language patterns
    if re.search(r'[\u0900-\u097F]', message):  # Devanagari (Hindi/Marathi)
        if re.search(r'[ठड़ढ़ण]', message):  # Marathi specific
            return 'mr'
        return 'hi'
    elif re.search(r'[\u0980-\u09FF]', message):  # Bengali script
        if re.search(r'[ৰৱ]', message):  # Assamese specific
            return 'as'
        return 'bn'
    elif re.search(r'[\u0B80-\u0BFF]', message):  # Tamil
        return 'ta'
    elif re.search(r'[\u0C00-\u0C7F]', message):  # Telugu
        return 'te'
    elif re.search(r'[\u0C80-\u0CFF]', message):  # Kannada
        return 'kn'
    elif re.search(r'[\u0D00-\u0D7F]', message):  # Malayalam
        return 'ml'
    elif re.search(r'[\u0A80-\u0AFF]', message):  # Gujarati
        return 'gu'
    elif re.search(r'[\u0A00-\u0A7F]', message):  # Punjabi
        return 'pa'
    elif re.search(r'[\u0B00-\u0B7F]', message):  # Oriya
        return 'or'
    elif re.search(r'[\u0600-\u06FF\u0750-\u077F]', message):  # Arabic/Urdu
        return 'ur'
    # Global languages
    elif re.search(r'[¿¡ñáéíóúü]', message):
        return 'es'
    elif re.search(r'[àâäéèêëïîôöùûüÿç]', message):
        return 'fr'
    elif re.search(r'[äöüßÄÖÜ]', message):
        return 'de'
    elif re.search(r'[\u4e00-\u9fff]', message):
        return 'zh'
    
    # Default to English
    return 'en'

@chat_bp.route('/send', methods=['POST', 'OPTIONS'])
@token_required
def send_message():
    """Send a message to the multilingual chatbot with language preference support"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Import here to avoid circular imports
        from ai.chatbot import MultilingualChatbotService
        chatbot_service = MultilingualChatbotService()
        
        current_user = g.current_user  # Use g instead of request
        
        # Enhanced JSON data parsing with multiple fallback methods
        logger.debug(f"Request method: {request.method}")
        logger.debug(f"Content-Type: {request.content_type}")
        
        data = None
        
        # Method 1: Standard get_json() with proper content type checking
        try:
            if request.is_json or 'application/json' in str(request.content_type):
                data = request.get_json()
                if data:
                    logger.debug(f"Successfully got JSON via get_json(): {data}")
        except Exception as e:
            logger.warning(f"get_json() failed: {str(e)}")
        
        # Method 2: Force JSON parsing if content type is wrong but data looks like JSON
        if not data:
            try:
                data = request.get_json(force=True)
                if data:
                    logger.debug(f"Successfully got JSON via get_json(force=True): {data}")
            except Exception as e:
                logger.warning(f"get_json(force=True) failed: {str(e)}")
        
        # Method 3: Manual JSON parsing from raw data
        if not data:
            try:
                raw_data = request.get_data(as_text=True)
                if raw_data and raw_data.strip():
                    logger.debug(f"Raw request data length: {len(raw_data)}")
                    # Check if it looks like JSON
                    if raw_data.strip().startswith(('{', '[')):
                        data = json.loads(raw_data)
                        logger.debug(f"Successfully parsed JSON manually: {data}")
            except Exception as e:
                logger.warning(f"Manual JSON parsing failed: {str(e)}")
        
        # Check if we got any data
        if not data:
            logger.error("No JSON data could be parsed from request")
            return jsonify({
                'error': 'No JSON data provided. Please ensure Content-Type is application/json and body contains valid JSON.',
                'debug_info': {
                    'content_type': request.content_type,
                    'method': request.method,
                    'has_data': bool(request.get_data()),
                    'data_length': len(request.get_data()) if request.get_data() else 0,
                    'is_json': request.is_json,
                    'has_form_data': bool(request.form)
                }
            }), 400
        
        # Validate that data is a dictionary
        if not isinstance(data, dict):
            logger.error(f"Parsed data is not a dictionary: {type(data)}")
            return jsonify({
                'error': 'Invalid JSON format. Expected a JSON object.',
                'received_type': str(type(data))
            }), 400
        
        # Extract message and language preferences
        message = data.get('message')
        session_id = data.get('session_id')
        
        # NEW: Extract language preference parameters
        preferred_language = data.get('preferred_language')
        auto_detect_input_language = data.get('auto_detect_input_language', True)
        
        # Validate required fields
        if not message:
            return jsonify({'error': 'Message is required'}), 400
        
        if not isinstance(message, str):
            return jsonify({'error': 'Message must be a string'}), 400
        
        if not message.strip():
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        logger.info(f"Processing message: {message[:50]}{'...' if len(message) > 50 else ''} "
                   f"for user: {current_user['username']}")
        
        # STEP 1: Detect input language (if auto-detection is enabled)
        detected_input_language = None
        if auto_detect_input_language:
            detected_input_language = detect_message_language(message, chatbot_service)
            logger.info(f"Detected input language: {detected_input_language}")
        else:
            logger.info("Auto-detection disabled, input language not detected")
        
        # STEP 2: Determine response language based on user preference
        if preferred_language and isinstance(preferred_language, str) and preferred_language.strip():
            # User has specified a preferred language - use it for response
            response_language = preferred_language.strip().lower()
            logger.info(f"Using preferred response language: {response_language}")
        elif detected_input_language:
            # No preference specified, use detected input language
            response_language = detected_input_language
            logger.info(f"Using detected input language as response language: {response_language}")
        else:
            # Fallback to English
            response_language = 'en'
            logger.info("Falling back to English for response language")
        
        # STEP 3: Handle session creation or retrieval with language tracking
        is_new_session = False
        current_session_language = None
        
        if not session_id:
            # Create new session with response language as initial language
            try:
                title = session_manager.create_title_from_prompt(message)
                session_name = f"{title}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
                session_id = session_manager.create_session(
                    name=session_name,
                    title=title,
                    username=current_user['username'],
                    initial_language=response_language
                )
                is_new_session = True
                current_session_language = response_language
                logger.info(f"Created new session: {session_id} with initial language: {response_language}")
            except Exception as e:
                logger.error(f"Failed to create session: {e}")
                return jsonify({'error': f'Failed to create session: {str(e)}'}), 500
        else:
            # Get existing session and its current language
            try:
                user_sessions = session_manager.get_sessions(current_user['username'])
                if not any(s['id'] == session_id for s in user_sessions):
                    return jsonify({'error': 'Session not found or access denied'}), 404
                
                current_session_language = session_manager.get_session_language(session_id, current_user['username'])
                if not current_session_language:
                    current_session_language = 'en'  # Default fallback
                
                logger.info(f"Existing session: {session_id}, current language: {current_session_language}")
                
            except Exception as e:
                logger.error(f"Failed to verify session: {e}")
                return jsonify({'error': f'Failed to verify session: {str(e)}'}), 500
        
        # STEP 4: Handle language switches and track changes
        language_switched = False
        
        if not is_new_session and current_session_language != response_language:
            # Language has switched during the conversation
            language_switched = True
            logger.info(f"Language switch detected: {current_session_language} -> {response_language}")
            
            # Update session language to the new response language
            session_manager.set_session_language(session_id, current_user['username'], response_language)
            session_manager.add_language_change_to_history(
                session_id, current_user['username'], 
                current_session_language, response_language, 
                "user_preference" if preferred_language else "input_detection"
            )
            current_session_language = response_language
        
        # STEP 5: Get existing messages and add new user message
        try:
            messages = session_manager.get_session_messages(session_id, current_user['username'])
        except Exception as e:
            logger.error(f"Failed to get session messages: {e}")
            messages = []  # Start with empty messages if retrieval fails
        
        # Store the user message with language metadata
        user_message = {
            'role': 'user',
            'content': message,
            'timestamp': datetime.datetime.now().isoformat(),
            'language': detected_input_language or 'unknown',
            'is_language_switch': language_switched,
            'preferred_response_language': response_language
        }
        messages.append(user_message)
        
        # Convert messages to chat history format for the AI (tuples of user, assistant)
        chat_history = []
        for i in range(0, len(messages)-1, 2):  # Process in pairs
            if i+1 < len(messages)-1:  # Ensure we have both user and assistant message
                if (messages[i].get('role') == 'user' and 
                    messages[i+1].get('role') == 'assistant'):
                    chat_history.append((messages[i]['content'], messages[i+1]['content']))
        
        # STEP 6: Get AI response using the enhanced multilingual processing
        logger.info(f"Getting AI response in language: {response_language}")
        processing_start = datetime.datetime.now()
        
        try:
            # Use the enhanced multilingual processing with proper language preferences
            answer, source_docs = chatbot_service.process_message_with_language(
                message=message,
                chat_history=chat_history,
                username=current_user['username'],
                preferred_language=response_language,  # Use the determined response language
                auto_detect_language=auto_detect_input_language,
                session_language=current_session_language  # Pass session context
            )
            
            processing_time = (datetime.datetime.now() - processing_start).total_seconds()
            logger.info(f"Got AI response in {processing_time:.2f}s: {answer[:50]}{'...' if len(answer) > 50 else ''}")
            
            # Create processing metadata
            processing_metadata = {
                'input_language': detected_input_language or 'unknown',
                'response_language': response_language,
                'session_language': current_session_language,
                'language_switched': language_switched,
                'is_new_session': is_new_session,
                'auto_detect_enabled': auto_detect_input_language,
                'user_specified_preference': bool(preferred_language),
                'processing_time': processing_time,
                'model_used': 'multilingual_enhanced',
                'fallback_used': False
            }
            
        except Exception as e:
            logger.error(f"Enhanced multilingual AI service error: {str(e)}")
            
            # Fallback to basic processing
            try:
                logger.info("Trying fallback to basic processing...")
                answer, source_docs = chatbot_service.process_message(
                    message, chat_history, current_user['username']
                )
                processing_time = (datetime.datetime.now() - processing_start).total_seconds()
                processing_metadata = {
                    'fallback_used': True,
                    'error': str(e),
                    'response_language': 'en',
                    'processing_time': processing_time,
                    'model_used': 'basic_fallback'
                }
                response_language = 'en'  # Fallback to English
                logger.info(f"Fallback successful in {processing_time:.2f}s")
                
            except Exception as fallback_error:
                logger.error(f"Fallback AI service also failed: {str(fallback_error)}")
                return jsonify({
                    'error': f'AI service error: {str(fallback_error)}',
                    'details': {
                        'primary_error': str(e),
                        'fallback_error': str(fallback_error),
                        'timestamp': datetime.datetime.now().isoformat()
                    }
                }), 500
        
        # Ensure we have valid responses
        if not answer or not isinstance(answer, str):
            logger.error("AI service returned invalid response")
            return jsonify({'error': 'AI service returned invalid response'}), 500
        
        # Add AI response to messages with comprehensive metadata
        assistant_message = {
            'role': 'assistant',
            'content': answer,
            'timestamp': datetime.datetime.now().isoformat(),
            'language': response_language,
            'input_language': detected_input_language or 'unknown',
            'source_documents_count': len(source_docs) if source_docs else 0,
            'processing_metadata': processing_metadata
        }
        messages.append(assistant_message)
        
        # STEP 7: Save updated messages with session language tracking
        try:
            session_manager.save_session_messages(
                session_id,
                messages,
                current_user['username'],
                session_language=current_session_language
            )
            logger.debug("Session messages saved successfully with language tracking")
        except Exception as e:
            logger.error(f"Error saving session: {str(e)}")
            # Still return the response even if saving fails, but note the error
            processing_metadata['save_error'] = str(e)
        
        # STEP 8: Prepare comprehensive response with language information
        response_data = {
            'message': 'Message sent successfully',
            'response': answer,
            'session_id': session_id,
            'timestamp': datetime.datetime.now().isoformat(),
            'language_info': {
                'detected_input_language': detected_input_language or 'unknown',
                'response_language': response_language,
                'session_language': current_session_language,
                'language_switched': language_switched,
                'is_new_session': is_new_session,
                'user_specified_preference': bool(preferred_language),
                'auto_detect_enabled': auto_detect_input_language,
                'language_determination': 'user_preference' if preferred_language else 'auto_detect' if detected_input_language else 'fallback'
            },
            'source_documents_count': len(source_docs) if source_docs else 0,
            'processing_time': processing_metadata.get('processing_time', 0),
            'model_info': {
                'model_used': processing_metadata.get('model_used', 'unknown'),
                'translation_available': chatbot_service.translation_available if hasattr(chatbot_service, 'translation_available') else False
            }
        }
        
        # Add informational messages for language switches
        if language_switched:
            response_data['language_info']['switch_message'] = f"Language switched from {current_session_language} to {response_language}"
        
        if is_new_session:
            response_data['language_info']['initial_message'] = f"New session started with response language: {response_language}"
        
        if preferred_language:
            response_data['language_info']['preference_message'] = f"Response generated in user-preferred language: {response_language}"
        
        # Add error information if there were issues
        if 'error' in processing_metadata:
            response_data['warnings'] = {
                'primary_processing_error': processing_metadata['error'],
                'fallback_used': True
            }
        
        if 'save_error' in processing_metadata:
            response_data['warnings'] = response_data.get('warnings', {})
            response_data['warnings']['session_save_error'] = processing_metadata['save_error']
        
        return jsonify(response_data), 200
        
    except json.JSONDecodeError as e:
        logger.error(f"JSON parsing error: {str(e)}")
        return jsonify({
            'error': 'Invalid JSON format',
            'details': str(e)
        }), 400
    except Exception as e:
        logger.error(f"Unexpected error in send_message: {str(e)}", exc_info=True)
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@chat_bp.route('/languages', methods=['GET', 'OPTIONS'])
@token_required
def get_supported_languages():
    """Get supported languages for translation"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import MultilingualChatbotService
        chatbot_service = MultilingualChatbotService()
        
        # Get supported languages with comprehensive error handling
        try:
            supported_languages = chatbot_service.get_supported_languages()
        except Exception as e:
            logger.error(f"Failed to get supported languages: {e}")
            supported_languages = {
                'error': str(e),
                'fallback_languages': [{'code': 'en', 'name': 'English'}],
                'service_status': 'error'
            }
        
        return jsonify({
            'message': 'Supported languages retrieved successfully',
            'languages': supported_languages,
            'default_language': 'en',
            'language_behavior': {
                'preferred_language_support': 'You can specify preferred_language in requests',
                'input_detection': 'Automatic detection for each message (when auto_detect_input_language is true)',
                'response_strategy': 'Responds in preferred_language if specified, otherwise matches input language',
                'session_language': 'Tracks session language preferences and switches'
            },
            'recommended_indian_languages': ['hi', 'bn', 'ta', 'te', 'mr', 'gu', 'kn', 'ml', 'pa', 'ur', 'or'],
            'service_available': 'error' not in supported_languages,
            'timestamp': datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error getting supported languages: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'fallback_info': {
                'message': 'Service unavailable, English only',
                'languages': {'fallback_languages': [{'code': 'en', 'name': 'English'}]}
            }
        }), 500

@chat_bp.route('/suggestions', methods=['GET', 'OPTIONS'])
@token_required
def get_conversation_suggestions():
    """Get conversation suggestions in session or preferred language"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import MultilingualChatbotService
        chatbot_service = MultilingualChatbotService()
        
        current_user = g.current_user
        
        # Check if session language is specified
        session_id = request.args.get('session_id')
        preferred_language = request.args.get('language', 'en')
        
        # If session_id is provided, get session language
        if session_id:
            try:
                session_language = session_manager.get_session_language(session_id, current_user['username'])
                if session_language:
                    preferred_language = session_language
                    logger.info(f"Using session language for suggestions: {preferred_language}")
            except Exception as e:
                logger.warning(f"Could not get session language: {e}")
        
        # Validate language parameter
        if not isinstance(preferred_language, str) or not preferred_language.strip():
            preferred_language = 'en'
        
        # Get suggestions with error handling
        try:
            suggestions = chatbot_service.get_conversation_suggestions(
                username=current_user['username'],
                user_language=preferred_language
            )
        except Exception as e:
            logger.error(f"Failed to get conversation suggestions: {e}")
            # Fallback suggestions in English
            suggestions = [
                "What can you help me with?",
                "How do you work?",
                "What types of questions can I ask?",
                "Upload a document to get started"
            ]
        
        return jsonify({
            'message': 'Conversation suggestions retrieved successfully',
            'suggestions': suggestions,
            'language': preferred_language,
            'count': len(suggestions),
            'language_behavior': 'Suggestions adapt to current session language or specified preference',
            'timestamp': datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error getting conversation suggestions: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'fallback_suggestions': [
                "What can you help me with?",
                "How do you work?",
                "Upload a document to get started"
            ]
        }), 500

@chat_bp.route('/translate', methods=['POST', 'OPTIONS'])
@token_required
def translate_text():
    """Direct translation endpoint for testing"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import MultilingualChatbotService
        chatbot_service = MultilingualChatbotService()
        
        # Parse JSON with error handling
        try:
            data = request.get_json(force=True)
        except Exception as e:
            return jsonify({
                'error': 'Invalid JSON format',
                'details': str(e)
            }), 400
        
        if not data or not isinstance(data, dict):
            return jsonify({'error': 'No JSON data provided'}), 400
        
        text = data.get('text')
        source_lang = data.get('source_language', 'auto')  # Support auto-detection
        target_lang = data.get('target_language', 'en')
        
        # Validate inputs
        if not text:
            return jsonify({'error': 'Text is required'}), 400
        
        if not isinstance(text, str):
            return jsonify({'error': 'Text must be a string'}), 400
        
        if not text.strip():
            return jsonify({'error': 'Text cannot be empty'}), 400
        
        # Handle auto-detection of source language
        if source_lang == 'auto':
            source_lang = detect_message_language(text, chatbot_service)
            logger.info(f"Auto-detected source language: {source_lang}")
        
        if not isinstance(source_lang, str) or not isinstance(target_lang, str):
            return jsonify({'error': 'Source and target languages must be strings'}), 400
        
        # Perform translation with comprehensive error handling
        try:
            translation_result = chatbot_service.translate_text(text, source_lang, target_lang)
        except Exception as e:
            logger.error(f"Translation service error: {e}")
            translation_result = {
                'error': str(e),
                'original_text': text,
                'success': False,
                'service_status': 'error'
            }
        
        if translation_result.get('success'):
            return jsonify({
                'message': 'Translation completed successfully',
                'original_text': text,
                'translated_text': translation_result['translated_text'],
                'source_language': source_lang,
                'target_language': target_lang,
                'auto_detected_source': data.get('source_language') == 'auto',
                'processing_time': translation_result.get('processing_time', 0),
                'service_status': translation_result.get('service_status', 'available'),
                'timestamp': datetime.datetime.now().isoformat()
            }), 200
        else:
            return jsonify({
                'error': 'Translation failed',
                'details': translation_result.get('error', 'Unknown error'),
                'original_text': text,
                'source_language': source_lang,
                'target_language': target_lang,
                'service_status': translation_result.get('service_status', 'error'),
                'timestamp': datetime.datetime.now().isoformat()
            }), 500
        
    except Exception as e:
        logger.error(f"Error in translation endpoint: {str(e)}")
        return jsonify({
            'error': f'Translation error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@chat_bp.route('/detect-language', methods=['POST', 'OPTIONS'])
@token_required
def detect_language():
    """Language detection endpoint"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import MultilingualChatbotService
        chatbot_service = MultilingualChatbotService()
        
        # Parse JSON with error handling
        try:
            data = request.get_json(force=True)
        except Exception as e:
            return jsonify({
                'error': 'Invalid JSON format',
                'details': str(e)
            }), 400
        
        if not data or 'text' not in data:
            return jsonify({'error': 'Text is required for language detection'}), 400
        
        text = data['text']
        
        # Validate text input
        if not isinstance(text, str):
            return jsonify({'error': 'Text must be a string'}), 400
        
        if not text.strip():
            return jsonify({'error': 'Text cannot be empty'}), 400
        
        # Detect language using both enhanced and fallback methods
        detected_language = detect_message_language(text, chatbot_service)
        
        # Try to get additional information from the translation service
        detection_result = {}
        service_available = False
        
        try:
            if hasattr(chatbot_service, 'translation_available') and chatbot_service.translation_available:
                detection_result = chatbot_service.detect_language(text)
                service_available = detection_result.get('service_available', False)
        except Exception as e:
            logger.debug(f"Enhanced detection failed: {e}")
        
        return jsonify({
            'message': 'Language detected successfully',
            'detected_language': detected_language,
            'confidence': detection_result.get('confidence', 'medium'),
            'language_info': detection_result.get('language_info', {}),
            'text_sample': text[:100] + ('...' if len(text) > 100 else ''),
            'service_available': service_available,
            'detection_method': 'enhanced' if service_available else 'pattern_based',
            'behavior_note': 'This detection is used when auto_detect_input_language is true',
            'timestamp': datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error in language detection endpoint: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'fallback_language': 'en',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@chat_bp.route('/session-language/<session_id>', methods=['GET', 'PUT', 'OPTIONS'])
@token_required
def manage_session_language(session_id):
    """Get or update session language preference"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    
    current_user = g.current_user
    
    try:
        # Verify session ownership
        user_sessions = session_manager.get_sessions(current_user['username'])
        if not any(s['id'] == session_id for s in user_sessions):
            return jsonify({'error': 'Session not found or access denied'}), 404
        
        if request.method == 'GET':
            # Get current session language
            session_language = session_manager.get_session_language(session_id, current_user['username'])
            language_history = session_manager.get_session_language_history(session_id, current_user['username'])
            
            return jsonify({
                'session_id': session_id,
                'current_language': session_language or 'en',
                'language_history': language_history,
                'language_changes': len(language_history),
                'message': 'Session language information retrieved successfully'
            }), 200
        
        elif request.method == 'PUT':
            # Update session language
            try:
                data = request.get_json(force=True)
            except Exception as e:
                return jsonify({
                    'error': 'Invalid JSON format',
                    'details': str(e)
                }), 400
            
            if not data or 'language' not in data:
                return jsonify({'error': 'Language is required'}), 400
            
            new_language = data['language']
            if not isinstance(new_language, str) or not new_language.strip():
                return jsonify({'error': 'Language must be a non-empty string'}), 400
            
            current_language = session_manager.get_session_language(session_id, current_user['username']) or 'en'
            
            if session_manager.set_session_language(session_id, current_user['username'], new_language):
                # Add to language history
                session_manager.add_language_change_to_history(
                    session_id, current_user['username'],
                    current_language, new_language, "manual_override"
                )
                
                return jsonify({
                    'message': 'Session language updated successfully',
                    'session_id': session_id,
                    'previous_language': current_language,
                    'new_language': new_language,
                    'updated_at': datetime.datetime.now().isoformat()
                }), 200
            else:
                return jsonify({'error': 'Failed to update session language'}), 500
        
    except Exception as e:
        logger.error(f"Error managing session language: {str(e)}")
        return jsonify({
            'error': f'Internal server error: {str(e)}',
            'timestamp': datetime.datetime.now().isoformat()
        }), 500

@chat_bp.route('/health', methods=['GET', 'OPTIONS'])
def chat_health():
    """Enhanced health check for chat service with language preference support"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        from ai.chatbot import MultilingualChatbotService
        
        # Check basic chatbot functionality
        basic_status = "unknown"
        translation_status = "unknown"
        supported_languages_count = 0
        model_info = {}
        language_detection_status = "unknown"
        
        try:
            chatbot_service = MultilingualChatbotService()
            basic_status = "ok"
            
            # Test language detection
            try:
                test_detection = detect_message_language("Hello world", chatbot_service)
                if test_detection:
                    language_detection_status = "ok"
            except Exception:
                language_detection_status = "basic"  # Fallback detection available
            
            # Check if translation service is available
            if hasattr(chatbot_service, 'translation_available'):
                if chatbot_service.translation_available:
                    # Check translation service status
                    try:
                        languages_info = chatbot_service.get_supported_languages()
                        
                        if 'error' not in languages_info:
                            translation_status = "ok"
                            supported_languages_count = languages_info.get('total_count', 0)
                            model_info = languages_info.get('models_available', {})
                        else:
                            translation_status = f"error: {languages_info['error'][:100]}"
                            
                    except Exception as e:
                        translation_status = f"check_failed: {str(e)[:100]}"
                else:
                    translation_status = "not_available"
            else:
                translation_status = "not_initialized"
                
        except Exception as e:
            basic_status = f"error: {str(e)[:100]}"
            translation_status = "initialization_failed"
        
        # Determine overall status
        overall_status = "ok"
        if basic_status != "ok":
            overall_status = "error"
        elif translation_status not in ["ok", "not_available"]:
            overall_status = "degraded"
        
        return jsonify({
            'status': overall_status,
            'service': 'multilingual_chat_with_language_preferences',
            'timestamp': datetime.datetime.now().isoformat(),
            'components': {
                'basic_chatbot': basic_status,
                'translation_service': translation_status,
                'language_detection': language_detection_status,
                'session_management': 'ok',
                'supported_languages': supported_languages_count,
                'document_processing': basic_status
            },
            'capabilities': {
                'preferred_language_support': True,
                'automatic_language_detection': True,
                'response_language_control': True,
                'session_language_tracking': True,
                'language_switching_detection': True,
                'multilingual_chat': translation_status == "ok",
                'fallback_detection': True,
                'indian_languages': translation_status == "ok",
                'document_processing': basic_status == "ok",
                'conversation_suggestions': True,
                'session_management': True
            },
            'language_behavior': {
                'preferred_language_priority': 'User-specified preferred_language takes precedence',
                'input_detection_fallback': 'Auto-detects input language when no preference given',
                'response_strategy': 'Always responds in preferred language if specified',
                'session_tracking': 'Track language changes within session',
                'language_switching': 'Support for changing response language mid-conversation'
            },
            'request_format': {
                'preferred_language': 'Optional - specify desired response language',
                'auto_detect_input_language': 'Optional boolean - enable/disable input detection',
                'example': {
                    'message': 'Who is Shakespeare\'s wife?',
                    'preferred_language': 'ta',
                    'auto_detect_input_language': True
                }
            },
            'models': model_info,
            'details': {
                'translation_models': {
                    'nllb200': model_info.get('nllb200', False)
                } if model_info else {},
                'fallback_available': basic_status == "ok" and language_detection_status in ["ok", "basic"]
            }
        }), 200
        
    except Exception as e:
        logger.error(f"Health check failed: {e}")
        return jsonify({
            'status': 'error',
            'service': 'multilingual_chat_with_language_preferences',
            'error': str(e),
            'timestamp': datetime.datetime.now().isoformat(),
            'components': {
                'basic_chatbot': 'unknown',
                'translation_service': 'unknown',
                'language_detection': 'unknown',
                'session_management': 'unknown'
            },
            'capabilities': {
                'preferred_language_support': False,
                'automatic_language_detection': False,
                'response_language_control': False,
                'session_language_tracking': False,
                'multilingual_chat': False,
                'language_detection': False,
                'indian_languages': False,
                'document_processing': False
            }
        }), 500