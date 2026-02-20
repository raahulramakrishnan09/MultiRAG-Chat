import jwt
import hashlib
import logging
from datetime import datetime, timedelta
from cryptography.fernet import Fernet
from functools import wraps
from flask import Blueprint, request, jsonify, current_app, g
import base64
import os

from config.settings import UserRole
from backend.models.user import UserManager

logger = logging.getLogger(__name__)

auth_bp = Blueprint('auth', __name__, url_prefix='/api/users')
user_manager = UserManager()

class TokenManager:
    def __init__(self, secret_key):
        self.secret_key = secret_key
        # Generate encryption key from secret key
        key = hashlib.sha256(secret_key.encode()).digest()
        self.cipher = Fernet(base64.urlsafe_b64encode(key))
    
    def generate_token(self, username, role, login_id):
        """Generate JWT token"""
        payload = {
            'username': username,
            'role': role,
            'login_id': login_id,
            'exp': datetime.utcnow() + timedelta(hours=24),  # 24-hour expiry
            'iat': datetime.utcnow(),
            'jti': hashlib.md5(f"{username}{datetime.utcnow()}".encode()).hexdigest()
        }
        
        # Fix for PyJWT 2.x - ensure string encoding
        try:
            token = jwt.encode(payload, self.secret_key, algorithm='HS256')
            # PyJWT 2.x returns string, older versions return bytes
            if isinstance(token, bytes):
                token = token.decode('utf-8')
            return token
        except Exception as e:
            logger.error(f"JWT encoding error: {str(e)}")
            raise
    
    def encrypt_token(self, token):
        """Encrypt the token for transmission"""
        try:
            encrypted_token = self.cipher.encrypt(token.encode())
            return base64.urlsafe_b64encode(encrypted_token).decode()
        except Exception as e:
            logger.error(f"Token encryption error: {str(e)}")
            raise
    
    def decrypt_token(self, encrypted_token):
        """Decrypt the received token"""
        try:
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_token.encode())
            decrypted_token = self.cipher.decrypt(encrypted_bytes)
            return decrypted_token.decode()
        except Exception as e:
            logger.error(f"Token decryption error: {str(e)}")
            return None
    
    def verify_token(self, encrypted_token):
        """Decrypt and verify JWT token"""
        try:
            # Decrypt first
            token = self.decrypt_token(encrypted_token)
            if not token:
                return None
            
            # Verify JWT
            payload = jwt.decode(token, self.secret_key, algorithms=['HS256'])
            return payload
        except jwt.ExpiredSignatureError:
            logger.warning("Token expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {str(e)}")
            return None
        except Exception as e:
            logger.error(f"Token verification error: {str(e)}")
            return None

# Initialize token manager
token_manager = None

def init_token_manager(app):
    """Initialize the token manager with app config"""
    global token_manager
    token_manager = TokenManager(app.config['SECRET_KEY'])
    logger.info("Token manager initialized successfully")

def token_required(f):
    """Enhanced decorator for protecting routes with JWT tokens"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        # Handle OPTIONS requests immediately for CORS preflight
        if request.method == "OPTIONS":
            return jsonify({}), 200
        
        # Check if token_manager is initialized
        if token_manager is None:
            logger.error("Token manager not initialized")
            return jsonify({'error': 'Authentication system not initialized'}), 500
        
        # Log request details for debugging
        logger.debug(f"Token validation for {request.method} {request.url}")
        
        # Get token from Authorization header
        auth_header = request.headers.get('Authorization')
        if not auth_header:
            logger.warning("Authorization header missing")
            return jsonify({'error': 'Authorization header missing'}), 401
        
        try:
            # Expected format: "Bearer <encrypted_token>"
            token_parts = auth_header.split(' ')
            if len(token_parts) != 2 or token_parts[0] != 'Bearer':
                logger.warning("Invalid authorization header format")
                return jsonify({'error': 'Invalid authorization header format'}), 401
            
            encrypted_token = token_parts[1]
            payload = token_manager.verify_token(encrypted_token)
            
            if not payload:
                logger.warning("Invalid or expired token")
                return jsonify({'error': 'Invalid or expired token'}), 401
            
            # Add user info to Flask's g object (not request)
            g.current_user = {
                'username': payload['username'],
                'role': UserRole(payload['role']),
                'login_id': payload['login_id']
            }
            
            logger.debug(f"Token validated for user: {payload['username']}")
            return f(*args, **kwargs)
            
        except Exception as e:
            logger.error(f"Token validation failed: {str(e)}")
            return jsonify({'error': f'Token validation failed: {str(e)}'}), 401
    
    return decorated_function

@auth_bp.route('/register', methods=['POST', 'OPTIONS'])
def register():
    """Register a new user"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Enhanced JSON parsing
        data = None
        try:
            data = request.get_json()
        except Exception:
            data = request.get_json(force=True)
        
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
        
        username = data.get('username')
        password = data.get('password')
        confirm_password = data.get('confirm_password')
        role = data.get('role')
        
        if not all([username, password, confirm_password, role]):
            return jsonify({'error': 'Username, password, confirm_password, and role are required'}), 400
        
        if password != confirm_password:
            return jsonify({'error': 'Password and confirm_password do not match'}), 400
        
        try:
            user_role = UserRole(role)
        except ValueError:
            return jsonify({'error': f'Invalid role. Must be one of: {[r.value for r in UserRole]}'}), 400
        
        success, msg = user_manager.register_user(username, password, user_role)
        
        if success:
            user = user_manager.get_user(username)
            if user:
                return jsonify({
                    'message': 'User registered successfully',
                    'username': username,
                    'role': role,
                    'login_id': user.login_id,
                    'created_at': user.created_at
                }), 201
            else:
                return jsonify({'error': 'User registered but could not retrieve user details'}), 500
        else:
            return jsonify({'error': msg}), 400
            
    except Exception as e:
        logger.error(f"Registration error: {str(e)}")
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@auth_bp.route('/login', methods=['POST', 'OPTIONS'])
def login():
    """Login user and return encrypted JWT token"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Check if token_manager is initialized
        if token_manager is None:
            logger.error("Token manager not initialized")
            return jsonify({'error': 'Authentication system not initialized'}), 500
            
        # Enhanced JSON parsing
        data = None
        try:
            data = request.get_json()
        except Exception:
            data = request.get_json(force=True)
        
        if not data:
            return jsonify({'error': 'No JSON data provided'}), 400
        
        username = data.get('username')
        password = data.get('password')
        role = data.get('role')
        
        if not all([username, password]):
            return jsonify({'error': 'Username and password are required'}), 400
        
        # Authenticate user
        success, error_msg, user_role = user_manager.authenticate(username, password)
        
        if not success:
            return jsonify({'error': error_msg or 'Invalid credentials'}), 401
        
        # Check if user_role is None
        if user_role is None:
            return jsonify({'error': 'User role not found'}), 401
        
        # Validate role if provided
        if role:
            try:
                provided_role = UserRole(role)
                if user_role != provided_role:
                    return jsonify({'error': 'Invalid role for this user'}), 401
            except ValueError:
                return jsonify({'error': f'Invalid role. Must be one of: {[r.value for r in UserRole]}'}), 400
        
        # Get user details
        user = user_manager.get_user(username)
        if not user:
            return jsonify({'error': 'User not found'}), 401
        
        # Generate and encrypt token
        token = token_manager.generate_token(username, user_role.value, user.login_id)
        encrypted_token = token_manager.encrypt_token(token)
        
        allowed_conf_levels = user_manager.get_allowed_confidentiality_levels(user_role)
        
        return jsonify({
            'message': 'Login successful',
            'username': username,
            'role': user_role.value,
            'login_id': user.login_id,
            'allowed_confidentiality_levels': allowed_conf_levels,
            'token': encrypted_token,  # Encrypted JWT token
            'token_type': 'Bearer',
            'expires_in': 86400  # 24 hours in seconds
        }), 200
        
    except Exception as e:
        logger.error(f"Login error: {str(e)}")
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@auth_bp.route('/logout', methods=['POST', 'OPTIONS'])
@token_required
def logout():
    """Logout user (client-side token removal)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        return jsonify({'message': 'Logged out successfully. Please remove token from client.'}), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@auth_bp.route('/info', methods=['GET', 'OPTIONS'])
@token_required
def get_user_info():
    """Get current user information from token"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        user = g.current_user  # Use g instead of request
        allowed_levels = user_manager.get_allowed_confidentiality_levels(user['role'])
        
        return jsonify({
            'username': user['username'],
            'role': user['role'].value,
            'login_id': user['login_id'],
            'allowed_confidentiality_levels': allowed_levels
        }), 200
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@auth_bp.route('/profile', methods=['GET', 'OPTIONS'])
@token_required
def get_user_profile():
    """Get current user profile"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
    return get_user_info()

@auth_bp.route('/refresh-token', methods=['POST', 'OPTIONS'])
@token_required
def refresh_token():
    """Refresh the JWT token"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        # Check if token_manager is initialized
        if token_manager is None:
            logger.error("Token manager not initialized")
            return jsonify({'error': 'Authentication system not initialized'}), 500
            
        user = g.current_user  # Use g instead of request
        
        # Generate new token
        new_token = token_manager.generate_token(
            user['username'], 
            user['role'].value, 
            user['login_id']
        )
        encrypted_token = token_manager.encrypt_token(new_token)
        
        return jsonify({
            'message': 'Token refreshed successfully',
            'token': encrypted_token,
            'token_type': 'Bearer',
            'expires_in': 86400
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

# Admin endpoints
@auth_bp.route('/lookup-by-login-id/<login_id>', methods=['GET', 'OPTIONS'])
@token_required
def lookup_by_login_id(login_id):
    """Lookup user by LoginID (admin feature)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user  # Use g instead of request
        if current_user['role'] != UserRole.ADMIN:
            return jsonify({'error': 'Admin access required'}), 403
        
        user = user_manager.get_user_by_login_id(login_id)
        if not user:
            return jsonify({'error': 'User not found with this LoginID'}), 404
        
        return jsonify({
            'username': user.username,
            'role': user.role.value,
            'login_id': user.login_id,
            'created_at': user.created_at
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500

@auth_bp.route('/all-users', methods=['GET', 'OPTIONS'])
@token_required
def get_all_users():
    """Get all users (admin only)"""
    if request.method == 'OPTIONS':
        return jsonify({}), 200
        
    try:
        current_user = g.current_user  # Use g instead of request
        if current_user['role'] != UserRole.ADMIN:
            return jsonify({'error': 'Admin access required'}), 403
        
        users = user_manager.get_all_users()
        return jsonify({
            'users': users,
            'total_count': len(users)
        }), 200
        
    except Exception as e:
        return jsonify({'error': f'Internal server error: {str(e)}'}), 500