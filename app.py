# Importing necessary libraries
from flask import Flask, request, jsonify
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ServerSelectionTimeoutError
from bson.objectid import ObjectId
import logging
import os
from datetime import datetime

# ==================== LOGGING CONFIGURATION ====================
# Logging configuration - for monitoring application execution
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# ==================== CONFIGURATION ====================
# Retrieving MongoDB connection details from environment variables
MONGO_HOST = os.environ.get("MONGO_HOST", "localhost")
MONGO_PORT = os.environ.get("MONGO_PORT", "27017")
MONGO_USER = os.environ.get("MONGO_USER", "admin")
MONGO_PASS = os.environ.get("MONGO_PASS", "admin")
DB_NAME = "BOOKSTORE"
COLLECTION_NAME = "books"

# Connection timeout in milliseconds
CONNECTION_TIMEOUT = 5000

# Constructing MongoDB connection URI
mongo_uri = f"mongodb://{MONGO_USER}:{MONGO_PASS}@{MONGO_HOST}:{MONGO_PORT}/"

# Global database connection variables
client = None
db = None

# ==================== DATABASE CONNECTION ====================
def connect_to_mongodb():
    """
    Connects to MongoDB and sets the global db variable
    """
    global client, db
    try:
        logger.info(f"Attempting to connect to MongoDB at {MONGO_HOST}:{MONGO_PORT}")
        client = MongoClient(mongo_uri, serverSelectionTimeoutMS=CONNECTION_TIMEOUT)
        # Send ping to test connection
        client.admin.command('ping')
        db = client[DB_NAME]
        logger.info(f"Successfully connected to MongoDB database: {DB_NAME}")
        return True
    except (ConnectionFailure, ServerSelectionTimeoutError) as e:
        logger.error(f"MongoDB Connection Error: {str(e)}")
        return False
    except Exception as e:
        logger.error(f"Unexpected connection error: {str(e)}")
        return False

# Connect to MongoDB when application starts
if not connect_to_mongodb():
    logger.warning("Failed to connect to MongoDB at startup. Retrying...")

# ==================== HELPER FUNCTIONS ====================
def validate_book_data(data):
    """
    Validate book data (title and author are required)
    """
    if not data:
        return False, "Request body cannot be empty"
    
    if not isinstance(data, dict):
        return False, "Request body must be JSON"
    
    if 'title' not in data or not data['title']:
        return False, "Title is required and cannot be empty"
    
    if 'author' not in data or not data['author']:
        return False, "Author is required and cannot be empty"
    
    # String length validation
    if len(data['title']) > 200:
        return False, "Title must be less than 200 characters"
    
    if len(data['author']) > 100:
        return False, "Author must be less than 100 characters"
    
    return True, "Valid"

def get_mongo_collection():
    """
    Get MongoDB collection. Reconnect if not connected.
    """
    global db
    if db is None:
        if not connect_to_mongodb():
            return None
    return db[COLLECTION_NAME]

# ==================== ROUTES ====================

# Main endpoint - Check system health
@app.route('/', methods=['GET'])
def home():
    try:
        # Send ping to MongoDB
        client.admin.command('ping')
        return jsonify({
            "message": "Python Bookstore API is Running!",
            "status": "OK",
            "database": "Connected",
            "timestamp": datetime.utcnow().isoformat()
        }), 200
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return jsonify({
            "message": "API is running but database connection failed",
            "status": "PARTIAL",
            "error": str(e)
        }), 503

# ==================== CREATE ====================
# Add Book
@app.route('/books', methods=['POST'])
def add_book():
    try:
        data = request.get_json()
        
        # Data validation
        is_valid, message = validate_book_data(data)
        if not is_valid:
            logger.warning(f"Invalid book data: {message}")
            return jsonify({"error": message}), 400
        
        # Get collection
        books_collection = get_mongo_collection()
        if books_collection is None:
            logger.error("Failed to get MongoDB collection")
            return jsonify({"error": "Database connection failed"}), 503
        
        # Insert book into database
        book_data = {
            "title": data['title'].strip(),
            "author": data['author'].strip(),
            "created_at": datetime.utcnow()
        }
        result = books_collection.insert_one(book_data)
        
        # Convert ObjectId and datetime to string format
        book_data['_id'] = str(result.inserted_id)
        book_data['created_at'] = book_data['created_at'].isoformat()
        
        logger.info(f"Book added successfully with ID: {result.inserted_id}")
        return jsonify({
            "message": "Book added successfully",
            "id": str(result.inserted_id),
            "book": book_data
        }), 201
        
    except Exception as e:
        logger.error(f"Error adding book: {str(e)}")
        return jsonify({"error": "Failed to add book", "details": str(e)}), 500

# ==================== READ ====================
# List All Books
@app.route('/books', methods=['GET'])
def get_books():
    try:
        # Get collection
        books_collection = get_mongo_collection()
        if books_collection is None:
            logger.error("Failed to get MongoDB collection")
            return jsonify({"error": "Database connection failed"}), 503
        
        # Query all books
        books = []
        for book in books_collection.find():
            book['_id'] = str(book['_id'])  # Convert ObjectId to string
            if 'created_at' in book:
                book['created_at'] = book['created_at'].isoformat()
            books.append(book)
        
        logger.info(f"Retrieved {len(books)} books")
        return jsonify({
            "count": len(books),
            "books": books
        }), 200
        
    except Exception as e:
        logger.error(f"Error retrieving books: {str(e)}")
        return jsonify({"error": "Failed to retrieve books", "details": str(e)}), 500

# Get Specific Book by ID
@app.route('/books/<id>', methods=['GET'])
def get_book_by_id(id):
    try:
        # ObjectId validation
        if not ObjectId.is_valid(id):
            logger.warning(f"Invalid ObjectId format: {id}")
            return jsonify({"error": "Invalid book ID format"}), 400
        
        # Get collection
        books_collection = get_mongo_collection()
        if books_collection is None:
            return jsonify({"error": "Database connection failed"}), 503
        
        # Find book by ID
        book = books_collection.find_one({"_id": ObjectId(id)})
        
        if not book:
            logger.info(f"Book not found with ID: {id}")
            return jsonify({"error": "Book not found"}), 404
        
        book['_id'] = str(book['_id'])
        if 'created_at' in book:
            book['created_at'] = book['created_at'].isoformat()
        
        logger.info(f"Retrieved book with ID: {id}")
        return jsonify(book), 200
        
    except Exception as e:
        logger.error(f"Error retrieving book by ID: {str(e)}")
        return jsonify({"error": "Failed to retrieve book", "details": str(e)}), 500

# ==================== UPDATE ====================
# Update Book
@app.route('/books/<id>', methods=['PUT'])
def update_book(id):
    try:
        # ObjectId validation
        if not ObjectId.is_valid(id):
            logger.warning(f"Invalid ObjectId format: {id}")
            return jsonify({"error": "Invalid book ID format"}), 400
        
        data = request.get_json()
        
        # Data validation
        is_valid, message = validate_book_data(data)
        if not is_valid:
            logger.warning(f"Invalid book data for update: {message}")
            return jsonify({"error": message}), 400
        
        # Get collection
        books_collection = get_mongo_collection()
        if books_collection is None:
            return jsonify({"error": "Database connection failed"}), 503
        
        # Update book
        update_data = {
            "title": data['title'].strip(),
            "author": data['author'].strip(),
            "updated_at": datetime.utcnow()
        }
        
        result = books_collection.update_one(
            {"_id": ObjectId(id)},
            {"$set": update_data}
        )
        
        if result.matched_count == 0:
            logger.info(f"Book not found for update with ID: {id}")
            return jsonify({"error": "Book not found"}), 404
        
        logger.info(f"Book updated successfully with ID: {id}")
        return jsonify({
            "message": "Book updated successfully",
            "id": id,
            "updated_fields": update_data
        }), 200
        
    except Exception as e:
        logger.error(f"Error updating book: {str(e)}")
        return jsonify({"error": "Failed to update book", "details": str(e)}), 500

# ==================== DELETE ====================
# Delete Book
@app.route('/books/<id>', methods=['DELETE'])
def delete_book(id):
    try:
        # ObjectId validation
        if not ObjectId.is_valid(id):
            logger.warning(f"Invalid ObjectId format: {id}")
            return jsonify({"error": "Invalid book ID format"}), 400
        
        # Get collection
        books_collection = get_mongo_collection()
        if books_collection is None:
            return jsonify({"error": "Database connection failed"}), 503
        
        # Delete book
        result = books_collection.delete_one({"_id": ObjectId(id)})
        
        if result.deleted_count == 0:
            logger.info(f"Book not found for deletion with ID: {id}")
            return jsonify({"error": "Book not found"}), 404
        
        logger.info(f"Book deleted successfully with ID: {id}")
        return jsonify({
            "message": "Book deleted successfully",
            "id": id
        }), 200
        
    except Exception as e:
        logger.error(f"Error deleting book: {str(e)}")
        return jsonify({"error": "Failed to delete book", "details": str(e)}), 500

# ==================== ERROR HANDLERS ====================
@app.errorhandler(404)
def not_found(error):
    logger.warning(f"Route not found: {request.path}")
    return jsonify({"error": "Route not found"}), 404

@app.errorhandler(500)
def internal_error(error):
    logger.error(f"Internal server error: {str(error)}")
    return jsonify({"error": "Internal server error"}), 500

# ==================== MAIN ====================
if __name__ == '__main__':
    # Start the application (Host 0.0.0.0 is required for external access from container)
    logger.info("Starting Flask application...")
    app.run(host='0.0.0.0', port=5000, debug=False)