from flask import Blueprint, jsonify, request, g
from config.settings import UserRole, ConfidentialityLevel
from backend.models.user import UserManager
from backend.api.auth import token_required

dropdown_bp = Blueprint('dropdown', __name__, url_prefix='/api/dropdown')
user_manager = UserManager()

@dropdown_bp.route('/roles', methods=['GET', 'OPTIONS'])
def get_available_roles():
    """Get all available user roles for dropdown"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        roles = [{'value': role.value, 'label': role.value} for role in UserRole]
        return jsonify({
            'message': 'Roles retrieved successfully',
            'roles': roles,
            'default': 'Select',
            'total_count': len(roles)
        }), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/confidentiality-levels', methods=['GET', 'OPTIONS'])
def get_confidentiality_levels():
    """Get all confidentiality levels for dropdown"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        levels = [{'value': level.value, 'label': level.value} for level in ConfidentialityLevel]
        return jsonify({
            'message': 'Confidentiality levels retrieved successfully',
            'levels': levels,
            'default': 'Select',
            'total_count': len(levels)
        }), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/user-allowed-confidentiality', methods=['GET', 'OPTIONS'])
@token_required
def get_user_allowed_confidentiality():
    """Get confidentiality levels allowed for current user"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        user_role = current_user['role']
        
        allowed_levels = user_manager.get_allowed_confidentiality_levels(user_role)
        
        # Convert to dropdown format with additional info
        levels_info = []
        for level in ConfidentialityLevel:
            is_allowed = level.value in allowed_levels
            levels_info.append({
                'value': level.value,
                'label': level.value,
                'allowed': is_allowed,
                'disabled': not is_allowed
            })
        
        # Also provide just the allowed ones for easier use
        allowed_only = [
            {'value': level, 'label': level} 
            for level in allowed_levels
        ]
        
        return jsonify({
            'message': 'User allowed confidentiality levels retrieved successfully',
            'all_levels': levels_info,
            'allowed_levels': allowed_only,
            'user_role': user_role.value,
            'username': current_user['username'],
            'default': 'Select',
            'allowed_count': len(allowed_only)
        }), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/role-permissions', methods=['GET', 'OPTIONS'])
def get_role_permissions():
    """Get detailed role permissions information"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        role_permissions = {}
        
        for role in UserRole:
            allowed_levels = user_manager.get_allowed_confidentiality_levels(role)
            role_permissions[role.value] = {
                'role': role.value,
                'allowed_confidentiality_levels': allowed_levels,
                'can_upload': len(allowed_levels) > 0,
                'permissions': {
                    'low': 'Low' in allowed_levels,
                    'medium': 'Medium' in allowed_levels,
                    'high': 'High' in allowed_levels
                },
                'access_count': len(allowed_levels)
            }
        
        return jsonify({
            'message': 'Role permissions retrieved successfully',
            'role_permissions': role_permissions,
            'confidentiality_hierarchy': ['Low', 'Medium', 'High'],
            'total_roles': len(UserRole),
            'total_levels': len(ConfidentialityLevel)
        }), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/language-preferences', methods=['GET', 'OPTIONS'])
def get_language_preferences_dropdown():
    """Get language options grouped by Global and Indian languages for dropdown"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Global Languages as specified by user
        global_languages = [
            {'label': 'Spanish', 'value': 'es'},
            {'label': 'French', 'value': 'fr'},
            {'label': 'German', 'value': 'de'},
            {'label': 'Chinese', 'value': 'zh'},
            {'label': 'Arabic', 'value': 'ar'}
        ]
        
        # Indian Languages as specified by user
        indian_languages = [
            {'label': 'Hindi', 'value': 'hi'},
            {'label': 'Bengali', 'value': 'bn'},
            {'label': 'Gujarati', 'value': 'gu'},
            {'label': 'Marathi', 'value': 'mr'},
            {'label': 'Tamil', 'value': 'ta'},
            {'label': 'Telugu', 'value': 'te'},
            {'label': 'Kannada', 'value': 'kn'},
            {'label': 'Malayalam', 'value': 'ml'},
            {'label': 'Punjabi', 'value': 'pa'},
            {'label': 'Oriya', 'value': 'or'},
            {'label': 'Assamese', 'value': 'as'},
            {'label': 'Urdu', 'value': 'ur'}
        ]
        
        # English as default/base language
        base_language = {'label': 'English', 'value': 'en'}
        
        # Quality preference options
        quality_preferences = [
            {'value': 'speed', 'label': 'Speed (Faster translation)'},
            {'value': 'balanced', 'label': 'Balanced (Recommended)'},
            {'value': 'accuracy', 'label': 'Accuracy (Better quality)'}
        ]
        
        # Boolean options
        boolean_options = [
            {'value': True, 'label': 'Yes'},
            {'value': False, 'label': 'No'}
        ]
        
        return jsonify({
            'message': 'Language preference options retrieved successfully',
            'global_languages': global_languages,
            'indian_languages': indian_languages,
            'base_language': base_language,
            'quality_preferences': quality_preferences,
            'boolean_options': boolean_options,
            'counts': {
                'global_languages': len(global_languages),
                'indian_languages': len(indian_languages),
                'total_languages': len(global_languages) + len(indian_languages) + 1  # +1 for English
            },
            'recommended': {
                'preferred_language': 'en',
                'fallback_language': 'en',
                'auto_detect_input': True,
                'quality_preference': 'balanced'
            },
            'usage_notes': {
                'global_languages': 'Major international languages supported by NLLB200',
                'indian_languages': 'Regional Indian languages with good NLLB200 support',
                'base_language': 'English serves as the base language for translations'
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/user-languages', methods=['GET', 'OPTIONS'])
@token_required
def get_user_language_dropdown():
    """Get user's current language settings (requires authentication)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user
        
        # Get user's current language preferences
        user_prefs = user_manager.get_user_language_preferences(current_user['username'])
        
        if not user_prefs:
            # Return defaults if no preferences found
            user_prefs = {
                'preferred_language': 'en',
                'auto_detect_input': True,
                'fallback_language': 'en',
                'translation_quality_preference': 'balanced'
            }
        
        # Get the grouped language data for context
        global_languages = [
            {'label': 'Spanish', 'value': 'es'},
            {'label': 'French', 'value': 'fr'},
            {'label': 'German', 'value': 'de'},
            {'label': 'Chinese', 'value': 'zh'},
            {'label': 'Arabic', 'value': 'ar'}
        ]
        
        indian_languages = [
            {'label': 'Hindi', 'value': 'hi'},
            {'label': 'Bengali', 'value': 'bn'},
            {'label': 'Gujarati', 'value': 'gu'},
            {'label': 'Marathi', 'value': 'mr'},
            {'label': 'Tamil', 'value': 'ta'},
            {'label': 'Telugu', 'value': 'te'},
            {'label': 'Kannada', 'value': 'kn'},
            {'label': 'Malayalam', 'value': 'ml'},
            {'label': 'Punjabi', 'value': 'pa'},
            {'label': 'Oriya', 'value': 'or'},
            {'label': 'Assamese', 'value': 'as'},
            {'label': 'Urdu', 'value': 'ur'}
        ]
        
        return jsonify({
            'message': 'User language settings retrieved successfully',
            'current_preferences': user_prefs,
            'username': current_user['username'],
            'available_languages': {
                'global_languages': global_languages,
                'indian_languages': indian_languages,
                'base_language': {'label': 'English', 'value': 'en'}
            },
            'quick_switch_languages': [
                {'value': 'en', 'label': 'English'},
                {'value': 'hi', 'label': 'Hindi'},
                {'value': user_prefs.get('preferred_language', 'en'), 'label': 'Current Preference'}
            ]
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/translation-models', methods=['GET', 'OPTIONS'])
def get_translation_models_dropdown():
    """Get available translation models for dropdown (NLLB200 only)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Simplified to NLLB200 only
        translation_models = [
            {
                'value': 'nllb200',
                'label': 'NLLB-200',
                'description': 'Facebook NLLB-200 multilingual translation model',
                'supported_languages': 200,
                'status': 'primary',
                'recommended': True
            }
        ]
        
        return jsonify({
            'message': 'Translation models retrieved successfully',
            'models': translation_models,
            'default_model': 'nllb200',
            'total_models': len(translation_models),
            'capabilities': {
                'multilingual_support': True,
                'indian_languages': True,
                'global_languages': True,
                'real_time_translation': True
            }
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@dropdown_bp.route('/health', methods=['GET', 'OPTIONS'])
def dropdown_health():
    """Health check for dropdown service"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Test basic functionality
        roles_count = len(UserRole)
        levels_count = len(ConfidentialityLevel)
        
        # Test user manager connection
        user_manager_status = "ok"
        try:
            # Try to load users to test database connectivity
            users_data = user_manager._load_users()
            user_count = len(users_data.get('users', {}))
            user_manager_status = "ok"
        except Exception as e:
            user_manager_status = f"warning: {str(e)[:100]}"
            user_count = 0
        
        # Count language options
        global_languages_count = 5  # Spanish, French, German, Chinese, Arabic
        indian_languages_count = 12  # All Indian languages
        total_languages = global_languages_count + indian_languages_count + 1  # +1 for English
        
        return jsonify({
            'status': 'ok' if user_manager_status == "ok" else 'degraded',
            'service': 'dropdown',
            'components': {
                'role_system': 'ok',
                'confidentiality_system': 'ok', 
                'user_manager': user_manager_status,
                'language_options': 'ok',
                'translation_models': 'ok'
            },
            'data': {
                'roles_available': roles_count,
                'confidentiality_levels_available': levels_count,
                'total_users': user_count,
                'global_languages': global_languages_count,
                'indian_languages': indian_languages_count,
                'total_languages': total_languages,
                'translation_models': 1  # NLLB200 only
            },
            'features': {
                'grouped_languages': True,
                'user_preferences': True,
                'role_permissions': True,
                'model_information': True
            }
        }), 200
        
    except Exception as e:
        return jsonify({
            'status': 'error',
            'service': 'dropdown',
            'error': str(e)
        }), 500