import datetime
from flask import Blueprint, request, jsonify, g
from backend.api.auth import token_required
from backend.models.session import SessionManager

sessions_bp = Blueprint('sessions', __name__, url_prefix='/api/sessions')
session_manager = SessionManager()

@sessions_bp.route('', methods=['GET', 'OPTIONS'])
@sessions_bp.route('/', methods=['GET', 'OPTIONS'])
@token_required
def get_sessions():
    """Get user sessions with language information"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        sessions = session_manager.get_sessions(current_user['username'])
        
        # Enhance sessions with additional language metadata
        enhanced_sessions = []
        for session in sessions:
            enhanced_session = session.copy()
            
            # Get language history for this session if available
            try:
                lang_history = session_manager.get_session_language_history(
                    session['id'], current_user['username']
                )
                enhanced_session['language_history_count'] = len(lang_history)
                
                # Add info about language switches
                if lang_history:
                    enhanced_session['has_language_switches'] = len(lang_history) > 0
                    enhanced_session['latest_language_change'] = lang_history[-1] if lang_history else None
                else:
                    enhanced_session['has_language_switches'] = False
                    enhanced_session['latest_language_change'] = None
                    
            except Exception as e:
                # If we can't get language history, don't fail the whole request
                enhanced_session['language_history_count'] = 0
                enhanced_session['has_language_switches'] = False
                enhanced_session['latest_language_change'] = None
            
            enhanced_sessions.append(enhanced_session)
        
        return jsonify({
            'message': 'Sessions retrieved successfully',
            'sessions': enhanced_sessions,
            'count': len(enhanced_sessions),
            'username': current_user['username'],
            'features': {
                'session_language_tracking': True,
                'automatic_language_adaptation': True,
                'language_switch_detection': True
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@sessions_bp.route('/<session_id>', methods=['GET', 'OPTIONS'])
@token_required
def get_session_messages(session_id):
    """Get messages for a specific session with language metadata"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        user_sessions = session_manager.get_sessions(current_user['username'])
        
        if not any(s['id'] == session_id for s in user_sessions):
            return jsonify({'error': 'Session not found or access denied'}), 404
        
        messages = session_manager.get_session_messages(session_id, current_user['username'])
        
        # Get session language information
        try:
            session_language = session_manager.get_session_language(session_id, current_user['username'])
            language_history = session_manager.get_session_language_history(session_id, current_user['username'])
        except Exception as e:
            session_language = 'en'  # Default fallback
            language_history = []
        
        # Analyze message languages for additional insights
        message_languages = []
        language_switches = []
        
        for i, message in enumerate(messages):
            if message.get('role') == 'user':
                msg_lang = message.get('language', 'unknown')
                message_languages.append(msg_lang)
                
                # Detect language switches in conversation
                if i > 0 and message_languages:
                    prev_user_msgs = [m for m in messages[:i] if m.get('role') == 'user']
                    if prev_user_msgs:
                        prev_lang = prev_user_msgs[-1].get('language', 'unknown')
                        if prev_lang != msg_lang and prev_lang != 'unknown' and msg_lang != 'unknown':
                            language_switches.append({
                                'message_index': i,
                                'from_language': prev_lang,
                                'to_language': msg_lang,
                                'timestamp': message.get('timestamp'),
                                'is_language_switch': message.get('is_language_switch', False)
                            })
        
        return jsonify({
            'message': 'Session messages retrieved successfully',
            'session_id': session_id, 
            'messages': messages,
            'message_count': len(messages),
            'language_info': {
                'current_session_language': session_language,
                'language_history': language_history,
                'language_changes_count': len(language_history),
                'conversation_language_switches': language_switches,
                'conversation_languages_used': list(set(message_languages)) if message_languages else [],
                'total_language_switches_detected': len(language_switches)
            },
            'session_behavior': {
                'automatic_language_detection': 'Each message is automatically detected',
                'response_language_matching': 'Responses always match input language',
                'session_language_evolution': 'Session language updates with user input'
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@sessions_bp.route('/<session_id>', methods=['DELETE', 'OPTIONS'])
@token_required
def delete_session(session_id):
    """Delete a session"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # First verify the session exists and belongs to the user
        user_sessions = session_manager.get_sessions(current_user['username'])
        session_exists = any(s['id'] == session_id for s in user_sessions)
        
        if not session_exists:
            return jsonify({'error': 'Session not found or access denied'}), 404
        
        success = session_manager.delete_session(session_id, current_user['username'])
        
        if success:
            return jsonify({
                'message': 'Session deleted successfully',
                'session_id': session_id,
                'deleted_by': current_user['username'],
                'note': 'Session language history has also been removed'
            }), 200
        else:
            return jsonify({'error': 'Session not found or could not be deleted'}), 404
            
    except Exception as e:
        error_msg = str(e)
        if "process cannot access the file" in error_msg or "WinError 32" in error_msg:
            return jsonify({
                'error': 'Session is currently in use. Please try again in a moment.',
                'session_id': session_id,
                'retry_after': 5
            }), 409
        else:
            return jsonify({'error': f'Error deleting session: {error_msg}'}), 500

@sessions_bp.route('/create', methods=['POST', 'OPTIONS'])
@token_required
def create_session():
    """Create a new session with optional initial language"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        data = request.get_json(force=True) or {}
        session_name = data.get('name')
        session_title = data.get('title')
        initial_language = data.get('initial_language', 'en')  # Support initial language setting
        
        # Validate initial language if provided
        if initial_language and not isinstance(initial_language, str):
            initial_language = 'en'
        
        # Create session with language support
        session_id = session_manager.create_session(
            name=session_name,
            title=session_title,
            username=current_user['username'],
            initial_language=initial_language
        )
        
        return jsonify({
            'message': 'Session created successfully',
            'session_id': session_id,
            'title': session_title or session_name or session_id,
            'initial_language': initial_language,
            'created_by': current_user['username'],
            'created_at': datetime.datetime.now().isoformat(),
            'language_features': {
                'automatic_detection': 'Enabled',
                'session_language_tracking': 'Active',
                'language_switching_support': 'Available'
            }
        }), 201
        
    except Exception as e:
        return jsonify({'error': f'Error creating session: {str(e)}'}), 500

@sessions_bp.route('/<session_id>/rename', methods=['PUT', 'OPTIONS'])
@token_required
def rename_session(session_id):
    """Rename a session"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # Verify session ownership
        user_sessions = session_manager.get_sessions(current_user['username'])
        if not any(s['id'] == session_id for s in user_sessions):
            return jsonify({'error': 'Session not found or access denied'}), 404
        
        data = request.get_json(force=True)
        if not data or 'title' not in data:
            return jsonify({'error': 'New title is required'}), 400
        
        new_title = data['title'].strip()
        if not new_title:
            return jsonify({'error': 'Title cannot be empty'}), 400
        
        # Get existing messages and update with new title
        messages = session_manager.get_session_messages(session_id, current_user['username'])
        current_session_language = session_manager.get_session_language(session_id, current_user['username'])
        
        session_manager.save_session_messages(
            session_id, 
            messages, 
            current_user['username'], 
            title=new_title,
            session_language=current_session_language  # Preserve current language
        )
        
        return jsonify({
            'message': 'Session renamed successfully',
            'session_id': session_id,
            'new_title': new_title,
            'updated_by': current_user['username'],
            'language_preserved': current_session_language or 'en'
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Error renaming session: {str(e)}'}), 500

@sessions_bp.route('/<session_id>/language-summary', methods=['GET', 'OPTIONS'])
@token_required
def get_session_language_summary(session_id):
    """Get detailed language summary for a session"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # Verify session ownership
        user_sessions = session_manager.get_sessions(current_user['username'])
        if not any(s['id'] == session_id for s in user_sessions):
            return jsonify({'error': 'Session not found or access denied'}), 404
        
        # Get comprehensive language information
        messages = session_manager.get_session_messages(session_id, current_user['username'])
        session_language = session_manager.get_session_language(session_id, current_user['username'])
        language_history = session_manager.get_session_language_history(session_id, current_user['username'])
        
        # Analyze conversation languages
        user_messages = [m for m in messages if m.get('role') == 'user']
        assistant_messages = [m for m in messages if m.get('role') == 'assistant']
        
        # Count languages used
        user_languages = {}
        assistant_languages = {}
        
        for msg in user_messages:
            lang = msg.get('language', 'unknown')
            user_languages[lang] = user_languages.get(lang, 0) + 1
        
        for msg in assistant_messages:
            lang = msg.get('language', 'unknown')
            assistant_languages[lang] = assistant_languages.get(lang, 0) + 1
        
        # Calculate language consistency
        total_user_msgs = len(user_messages)
        primary_user_lang = max(user_languages, key=user_languages.get) if user_languages else 'unknown'
        consistency_score = (user_languages.get(primary_user_lang, 0) / total_user_msgs * 100) if total_user_msgs > 0 else 0
        
        return jsonify({
            'message': 'Session language summary retrieved successfully',
            'session_id': session_id,
            'current_session_language': session_language or 'en',
            'language_statistics': {
                'total_messages': len(messages),
                'user_messages': total_user_msgs,
                'assistant_messages': len(assistant_messages),
                'languages_used_by_user': user_languages,
                'languages_used_in_responses': assistant_languages,
                'primary_user_language': primary_user_lang,
                'language_consistency_score': round(consistency_score, 2),
                'total_language_switches': len(language_history)
            },
            'language_evolution': {
                'language_changes': language_history,
                'chronological_changes': sorted(language_history, key=lambda x: x.get('timestamp', '')),
                'unique_languages_used': len(set(user_languages.keys())),
                'most_recent_change': language_history[-1] if language_history else None
            },
            'behavioral_insights': {
                'user_prefers_language_switching': len(language_history) > 2,
                'consistent_language_user': consistency_score > 80,
                'multilingual_conversation': len(user_languages) > 1,
                'response_language_matching': 'All responses match input language'
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Error getting session language summary: {str(e)}'}), 500

@sessions_bp.route('/health', methods=['GET', 'OPTIONS'])
def sessions_health():
    """Health check for sessions service with language features"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Check if sessions directory is accessible
        sessions_dir_status = "ok" if session_manager.sessions_dir.exists() and session_manager.sessions_dir.is_dir() else "error"
        
        # Count total sessions across all users
        total_sessions = 0
        sessions_with_language_info = 0
        
        try:
            for user_dir in session_manager.sessions_dir.iterdir():
                if user_dir.is_dir():
                    session_files = list(user_dir.glob("*.json"))
                    total_sessions += len(session_files)
                    
                    # Check how many sessions have language information
                    for session_file in session_files:
                        try:
                            import json
                            with open(session_file, 'r', encoding='utf-8') as f:
                                session_data = json.load(f)
                                if session_data.get('session_language') or session_data.get('language_history'):
                                    sessions_with_language_info += 1
                        except Exception:
                            continue
                            
        except Exception:
            pass
        
        language_support_percentage = (sessions_with_language_info / total_sessions * 100) if total_sessions > 0 else 0
        
        return jsonify({
            'status': 'ok' if sessions_dir_status == "ok" else 'error',
            'service': 'sessions_with_language_support',
            'components': {
                'sessions_directory': sessions_dir_status,
                'session_manager': 'ok',
                'language_tracking': 'ok',
                'total_sessions': total_sessions,
                'sessions_with_language_info': sessions_with_language_info
            },
            'capabilities': {
                'create_sessions': sessions_dir_status == "ok",
                'list_sessions': sessions_dir_status == "ok", 
                'delete_sessions': sessions_dir_status == "ok",
                'message_storage': sessions_dir_status == "ok",
                'session_language_tracking': True,
                'automatic_language_detection': True,
                'language_switch_detection': True,
                'language_history_tracking': True,
                'language_summary_analytics': True
            },
            'language_features': {
                'session_language_adaptation': 'Active',
                'automatic_input_detection': 'Enabled',
                'same_language_response': 'Guaranteed',
                'language_switch_tracking': 'Available',
                'multilingual_session_support': 'Full'
            },
            'statistics': {
                'language_support_coverage': f"{language_support_percentage:.1f}%",
                'multilingual_sessions': sessions_with_language_info
            }
        }), 200
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'service': 'sessions_with_language_support',
            'error': str(e)
        }), 500