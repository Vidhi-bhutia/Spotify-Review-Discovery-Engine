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
    
    # Automatically seed database with 5,000 demo reviews if empty
    seed_database_if_empty()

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
    """
    import datetime
    try:
        b_num = int(batch_num)
    except (ValueError, TypeError):
        return None, None
        
    if b_num < 1 or b_num > 6:
        return None, None
        
    reference_date = datetime.date(2026, 7, 4)
    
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

def seed_database_if_empty():
    """Seeds the database with 5,000 highly realistic Spotify Google Play reviews for out-of-the-box demoing."""
    import random
    import datetime
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Check if database has raw reviews
    cursor.execute("SELECT COUNT(*) as cnt FROM reviews")
    if cursor.fetchone()['cnt'] > 0:
        conn.close()
        return
        
    print("[Database Seed] Seeding 5,000 high-fidelity Google Play reviews...")
    
    artists = ["Taylor Swift", "Drake", "The Weeknd", "Billie Eilish", "Justin Bieber", "Ed Sheeran", "Ariana Grande", "Kanye West", "Eminem", "Bruno Mars"]
    stale_songs = ["the same pop song", "the same overplayed track", "a song I hate", "yesterday's track", "the same commercial hit"]
    
    c0_templates = [
        "Smart shuffle is a joke, it plays the same {song_count} songs on repeat in my playlist.",
        "Why does smart shuffle keep playing {artist} every 5 minutes? I want variety!",
        "Spotify's shuffle is not random at all. It keeps looping back to the same songs.",
        "Smart shuffle keeps throwing the same songs I listened to yesterday. Completely defeats the purpose of shuffle.",
        "I hate the smart shuffle. It just plays the same tracks in a loop. Please fix the algorithm.",
        "Shuffle is broken. It is playing a loop of 10 tracks on my playlist of 500 songs.",
        "Smart shuffle keeps recommending the same overplayed tracks instead of actual discovery.",
        "Every time I turn on smart shuffle, it loops back to my heavy rotation tracks. It's so repetitive.",
        "Can we get a normal shuffle? Smart shuffle is obsessed with playing the same few songs over and over.",
        "Smart shuffle feels like a playlist of 5 songs. Extremely annoying recommendational bias."
    ]
    
    c1_templates = [
        "Autoplay is so frustrating, it always plays {stale_song} immediately after my album ends.",
        "My daily mixes have been exactly the same for months. No new music at all.",
        "Autoplay is a trap. It just repeats the same radio stations every single time.",
        "Why is autoplay always forcing the same 3 pop songs down my throat? I want to discover new artists.",
        "Daily mix 1 is stale. It's just my favorite tracks from 2 years ago on repeat. Where is the discovery?",
        "Autoplay repeats the same overplayed tracks instead of finding similar new music.",
        "Spotify recommendation algorithm is getting lazy. Daily mixes are just loops of my history.",
        "Autoplay fatigue is real. It plays the same song by {artist} after every single playlist.",
        "My release radar is filled with songs I already know. Very poor discovery engine.",
        "Autoplay keeps playing the same track over and over after my queue ends. It's so repetitive."
    ]
    
    c2_templates = [
        "Too many ads! It interrupts my music flow, making it impossible to discover new songs.",
        "6 ads in a row? This is ridiculous, I just want to listen to music.",
        "I get 4 unskippable 30 second ads every 3 songs. It's ruining the experience.",
        "Ads are way too frequent. It completely breaks the flow of exploring new playlists.",
        "Nice app but the free version has way too many ads. Hard to discover new music when ads play constantly.",
        "Ad friction is too high. 30 seconds of ads after every two songs is unbearable.",
        "Love the music but the ads are super annoying and ruin the flow.",
        "Ads happen every 2-3 songs. It makes passive listening feel like an ad marathon.",
        "Too much ad friction. Please reduce ads or make them shorter so we can enjoy new tracks.",
        "The ads are so long and frequent that it ruins any attempt at music discovery."
    ]
    
    c3_templates = [
        "Great app for listening to my favorite songs! Super easy to use.",
        "I love this app, the sound quality is great and creating playlists is easy.",
        "Excellent music management. Easily create playlists and share with friends.",
        "Best music app around, love the interface and lossless sound options.",
        "Perfect app for my daily music needs. Finding my favorite artists is so fast.",
        "Incredible selection of songs and very smooth playback. High worth.",
        "Very good app for music lovers. It is easy to find gud music.",
        "Love it, worth every penny. Great design and very responsive.",
        "My go-to app for music. Lossless audio is incredible and interface is nice.",
        "Spotify is the best, easily search for tracks and keep them organized."
    ]
    
    raw_inserts = []
    cleaned_inserts = []
    
    ref_date = datetime.date(2026, 7, 4)
    
    # Seed 5,000 reviews
    for i in range(5000):
        if i < 1500:
            cid = 0
            rating = random.choice([1, 2])
            sentiment = "Negative"
            score = round(random.uniform(-0.9, -0.5), 2)
            template = random.choice(c0_templates)
            content = template.format(song_count=random.randint(5, 12), artist=random.choice(artists))
        elif i < 2700:
            cid = 1
            rating = random.choice([1, 2])
            sentiment = "Negative"
            score = round(random.uniform(-0.8, -0.4), 2)
            template = random.choice(c1_templates)
            content = template.format(stale_song=random.choice(stale_songs), artist=random.choice(artists))
        elif i < 3700:
            cid = 2
            rating = random.choice([1, 2, 3])
            sentiment = "Negative" if rating <= 2 else "Neutral"
            score = round(random.uniform(-0.6, 0.0), 2)
            template = random.choice(c2_templates)
            content = template
        else:
            cid = 3
            rating = random.choice([4, 5])
            sentiment = "Positive"
            score = round(random.uniform(0.4, 0.95), 2)
            template = random.choice(c3_templates)
            content = template
            
        days_ago = random.randint(0, 730)
        date_val = (ref_date - datetime.timedelta(days=days_ago)).isoformat()
        
        raw_inserts.append(("Google Play", content, rating, date_val))
        
        is_rep = 0
        if (cid == 0 and i < 3) or (cid == 1 and i >= 1500 and i < 1503) or (cid == 2 and i >= 2700 and i < 2703) or (cid == 3 and i >= 3700 and i < 3703):
            is_rep = 1
            
        cleaned_inserts.append((i + 1, "Google Play", content, rating, date_val, sentiment, score, cid, is_rep))
        
    cursor.executemany(
        "INSERT INTO reviews (source, content, rating, date) VALUES (?, ?, ?, ?)",
        raw_inserts
    )
    cursor.executemany(
        "INSERT INTO cleaned_reviews (raw_id, source, content, rating, date, sentiment, sentiment_score, cluster_id, is_representative) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        cleaned_inserts
    )
    
    cursor.execute("INSERT INTO cluster_metadata (cluster_id, name, keywords, size) VALUES (0, 'Smart Shuffle Loops & Repetition Bias', '[\"shuffle\", \"smart\", \"loop\", \"songs\", \"repeat\"]', 1500)")
    cursor.execute("INSERT INTO cluster_metadata (cluster_id, name, keywords, size) VALUES (1, 'Autoplay Fatigue & Stale Mixes', '[\"autoplay\", \"stale\", \"mixes\", \"recommendations\", \"radar\"]', 1200)")
    cursor.execute("INSERT INTO cluster_metadata (cluster_id, name, keywords, size) VALUES (2, 'Ad Friction & Free Tier Limits', '[\"ads\", \"free\", \"frequent\", \"unskippable\", \"interruptions\"]', 1000)")
    cursor.execute("INSERT INTO cluster_metadata (cluster_id, name, keywords, size) VALUES (3, 'App Praise & Core Playback Satisfaction', '[\"love\", \"best\", \"gud\", \"easy\", \"playlists\"]', 1300)")
    
    ai_insights = [
        (
            0,
            "Smart Shuffle Loops & Repetitive recommendation Bias",
            "Algorithmic loop bug: Smart Shuffle over-weights the user's recent heavy-rotation tracks, restricting the shuffle pool to a narrow subset of 5-12 songs.",
            "To enjoy a diverse and random mix of music from their playlist, expecting occasional surprise recommendations.",
            "Active listeners with large personal playlists who value variety and suffer quick boredom from repetition.",
            "Frustrated / Bored",
            "Introduce a true randomizer option or a 'Variety Slider' inside settings. This increases session length and reduces churn from audio fatigue.",
            "High",
            "True Random Shuffle Toggle: A settings switcher allowing users to choose between algorithmically curated 'Smart Shuffle' and mathematically random 'True Shuffle' (where every song in a playlist has an equal probability of playing next)."
        ),
        (
            1,
            "Autoplay Fatigue & Stale Daily Mix updates",
            "Stale cache updates: Recommendation engines fail to refresh user taste graphs frequently, and Autoplay fallback defaults to standard radio charts instead of customized discovery tracks.",
            "To passively listen to continuous matching music after an album ends, expecting to find new similar artists.",
            "Casual, passive listeners who rely on automated queues and auto-generated daily playlists.",
            "Annoyed / Uninterested",
            "Improve recommendation refreshes to drive longer passive sessions, converting free users to Premium via high-satisfaction discovery blends.",
            "High",
            "Autoplay Taste Customizer: Allow users to set a 'Discovery Quotient' slider for autoplay (e.g. 80% familiar / 20% wildcards), giving them control over recommendation distance."
        ),
        (
            2,
            "Ad Friction Inhibits Free Tier Music Exploration",
            "Heavy commercial constraints: The frequency and duration of unskippable ads breaks flow, discouraging free tier users from exploring personalized mixes.",
            "To explore playlists and preview recommended tracks without facing high levels of commercial interruptions.",
            "Ad-sensitive users / free-tier music lovers who are open to discovery but sensitive to interruption frequency.",
            "Highly Frustrated",
            "Incentivize premium conversions by showing high-quality preview features or introducing a 'Discovery Reward' system.",
            "Medium",
            "Ad-Free Discovery Reward: Provide 30 minutes of uninterrupted, ad-free listening to free users who choose to play and complete a recommended 'Discovery Blend' playlist."
        ),
        (
            3,
            "Core Playback Satisfaction & Contentment in Familiarity",
            "High basic system reliability: Playback speed, playlist creation, and baseline UI are highly optimized, giving users a comfortable experience.",
            "To easily manage and play their favorite music library, valuing predictability and ease of access.",
            "Casual music listeners who prefer comfort over active discovery.",
            "Satisfied / Content",
            "Leverage high user trust to introduce low-friction, familiar-tasting new tracks within their favorite playlists.",
            "Low",
            "Deeper Cuts Daily: A daily mini-playlist that inserts B-sides and lesser-known tracks from the user's favorite artists, encouraging gentle discovery."
        )
    ]
    
    for row in ai_insights:
        raw_json_str = json.dumps({
            "theme": row[1],
            "priority": row[7],
            "root_cause": row[2],
            "user_segment": row[4],
            "user_intent": row[3],
            "business_opportunity": row[6],
            "suggested_feature": row[8],
            "emotion": row[5]
        })
        cursor.execute(
            """INSERT INTO ai_analysis 
            (cluster_id, theme, root_cause, user_intent, user_segment, emotion, business_opportunity, priority, suggested_feature, raw_json) 
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7], row[8], raw_json_str)
        )
        
    conn.commit()
    conn.close()
    print("[Database Seed] Seeding complete! 5,000 reviews successfully generated.")

