import sqlite3
import os
import json
import hashlib
from config import DATABASE

def get_db_connection():
    # Adding timeout to prevent locked database operational errors on concurrent writes
    conn = sqlite3.connect(DATABASE, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    """Initializes the database schema if tables do not exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Enable WAL mode for better concurrency handling
    try:
        cursor.execute("PRAGMA journal_mode=WAL;")
    except Exception as e:
        print(f"Could not enable WAL mode: {e}")
    
    # 1. Raw Reviews Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source TEXT NOT NULL,          -- 'Google Play', 'App Store', 'Reddit'
            content TEXT NOT NULL,
            rating INTEGER,                -- 1 to 5 stars, or null for Reddit
            date TEXT,                     -- ISO format or date string
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 2. Cleaned Reviews Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cleaned_reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            raw_id INTEGER,
            source TEXT NOT NULL,
            content TEXT NOT NULL,
            rating INTEGER,
            date TEXT,
            sentiment TEXT,                -- 'Positive', 'Neutral', 'Negative'
            sentiment_score REAL,          -- Numerical sentiment score
            cluster_id INTEGER DEFAULT -1,  -- KMeans cluster id
            is_representative INTEGER DEFAULT 0, -- 1 if chosen as representative, 0 otherwise
            FOREIGN KEY (raw_id) REFERENCES reviews (id) ON DELETE SET NULL
        )
    ''')
    
    # 3. Cluster Metadata Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS cluster_metadata (
            cluster_id INTEGER PRIMARY KEY,
            name TEXT,                     -- e.g., 'Cluster 0'
            keywords TEXT,                 -- JSON list of top keywords
            size INTEGER DEFAULT 0,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 4. AI Analysis Table (stores Gemini's structured responses per cluster)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ai_analysis (
            cluster_id INTEGER PRIMARY KEY,
            theme TEXT,
            root_cause TEXT,
            user_intent TEXT,
            user_segment TEXT,
            emotion TEXT,
            business_opportunity TEXT,
            priority TEXT,
            suggested_feature TEXT,
            raw_json TEXT,                 -- Full JSON output from Gemini
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (cluster_id) REFERENCES cluster_metadata (cluster_id) ON DELETE CASCADE
        )
    ''')
    
    # 5. Gemini Cache Table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS ai_cache (
            hash_key TEXT PRIMARY KEY,     -- Hash of the representative reviews input
            response_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 6. Pipeline Logs Table (to store logs for displaying on UI)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            level TEXT DEFAULT 'INFO',     -- INFO, WARNING, ERROR
            step TEXT,                     -- 'Collect', 'Clean', 'Local', 'AI', 'System'
            message TEXT NOT NULL,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    conn.commit()
    conn.close()

def add_log(step, message, level='INFO'):
    """Utility to write a log entry to database."""
    print(f"[{level}][{step}] {message}")
    
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO logs (step, message, level) VALUES (?, ?, ?)",
            (step, message, level)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        # Fallback if DB is locked - print to stdout to avoid crashing the pipeline
        print(f"[Fallback Log Error] Failed to write log: {e}")

def get_logs(limit=100):
    """Retrieves logs sorted by timestamp."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT level, step, message, timestamp FROM logs ORDER BY id DESC LIMIT ?",
            (limit,)
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]
    except Exception as e:
        print(f"Failed to fetch logs: {e}")
        return []

def clear_logs():
    """Clears all logs."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM logs")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Failed to clear logs: {e}")

def clear_reviews_and_analysis():
    """Clean up tables to rerun pipeline from scratch."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM reviews")
        cursor.execute("DELETE FROM cleaned_reviews")
        cursor.execute("DELETE FROM cluster_metadata")
        cursor.execute("DELETE FROM ai_analysis")
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Failed to clear database: {e}")
        raise e

def get_batch_date_range(batch_num):
    """
    Returns (start_date_str, end_date_str) in YYYY-MM-DD format for a given batch number (1 to 6).
    Batch 1: Months 1-4 (Recent)
    Batch 2: Months 5-8
    Batch 3: Months 9-12
    Batch 4: Months 13-16
    Batch 5: Months 17-20
    Batch 6: Months 21-24
    
    If batch_num is 0 or invalid, returns None, None (meaning all dates).
    """
    import datetime
    try:
        b_num = int(batch_num)
    except (ValueError, TypeError):
        return None, None
        
    if b_num < 1 or b_num > 6:
        return None, None
        
    reference_date = datetime.date(2026, 7, 4)
    
    # Precise days boundaries for 6 batches covering 730 days:
    bounds = [
        (0, 121),
        (122, 243),
        (244, 365),
        (366, 487),
        (488, 609),
        (610, 730)
    ]
    
    end_offset, start_offset = bounds[b_num - 1]
    
    end_date = reference_date - datetime.timedelta(days=end_offset)
    start_date = reference_date - datetime.timedelta(days=start_offset)
    
    return start_date.isoformat(), end_date.isoformat()

