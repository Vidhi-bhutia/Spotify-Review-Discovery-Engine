import os
import json
import hashlib
import sqlite3
import time
import google.generativeai as genai
from config import GEMINI_API_KEYS, GEMINI_MODELS
from database import get_db_connection, add_log

# Track current indices for rotating keys and models globally
_CURRENT_KEY_IDX = 0
_CURRENT_MODEL_IDX = 0

def get_hash(text):
    """Generates a stable md5 hash for caching lookup."""
    return hashlib.md5(text.encode('utf-8')).hexdigest()

def get_cached_response(hash_key):
    """Retrieves cached Gemini response from sqlite if exists."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute("SELECT response_json FROM ai_cache WHERE hash_key = ?", (hash_key,))
        row = cursor.fetchone()
        if row:
            return json.loads(row['response_json'])
    except Exception as e:
        print(f"Failed to query cache: {e}")
    finally:
        conn.close()
    return None

def save_to_cache(hash_key, response_dict):
    """Saves a successful Gemini response to cache."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            "INSERT OR REPLACE INTO ai_cache (hash_key, response_json) VALUES (?, ?)",
            (hash_key, json.dumps(response_dict))
        )
        conn.commit()
    except Exception as e:
        print(f"Failed to cache response: {e}")
    finally:
        conn.close()

def generate_fallback_analysis(cluster_id, keywords, representatives):
    """
    Generates a highly realistic, growth-oriented mock analysis aligned with Spotify's 
    strategic discovery goals if all API keys fail.
    """
    rep_text = " ".join(representatives).lower()
    
    if any(k in rep_text for k in ['shuffle', 'random', 'repeat', 'track', 'loop']):
        theme = "Smart Shuffle Algorithmic Bias & Repetitiveness"
        root_cause = "Smart Shuffle caching layers prioritize frequently-played, local, or sponsored tracks over a true randomized sequence, creating a loop of familiar songs."
        user_intent = "Enjoy diverse music selection from large playlists without manual track skipping or hearing the same songs repeatedly."
        user_segment = "Daily active Premium users with large personal archives and work playlists."
        emotion = "Frustrated"
        business_opportunity = "Increase session length and app engagement by offering fresh listening experiences and preventing user fatigue."
        priority = "High"
        suggested_feature = "Add a toggle for 'True Shuffle' (Fisher-Yates randomization) vs 'Smart Recommendation Shuffle', along with a 'Discovery Slider' to tune freshness."
    elif any(k in rep_text for k in ['autoplay', 'end', 'similar', 'artist']):
        theme = "Autoplay Artist Loop Trap"
        root_cause = "Autoplay algorithms fall back to a limited pool of high-commercial-weight artists after a playlist ends, causing user boredom."
        user_intent = "Discover new artists in similar genres seamlessly when a personal queue or playlist finishes."
        user_segment = "Passive music stream listeners and background music office workers."
        emotion = "Bored"
        business_opportunity = "Improve meaningful discovery of indie/emerging artists, driving up stream diversity metrics and artist payouts."
        priority = "High"
        suggested_feature = "Implement a 'Discover Autoplay' mode that excludes top 500 mainstream artists and serves adjacent emerging talent."
    elif any(k in rep_text for k in ['daily', 'mix', 'weekly', 'fresh']):
        theme = "Stale Personal Mix Recommendations"
        root_cause = "Daily Mixes and personalized playlists over-rely on a user's recent listening history, repeatedly serving the same 30 tracks."
        user_intent = "Access curated daily packages that balance favorite tracks with exciting new discoveries."
        user_segment = "Music enthusiast listeners who value personalized curation."
        emotion = "Disappointed"
        business_opportunity = "Increase subscription retention by delivering on the brand promise of superior personalization."
        priority = "Medium"
        suggested_feature = "Introduce a daily 'Wildcard Mix' that is 100% composed of highly relevant artists the user has never listened to."
    elif any(k in rep_text for k in ['ui', 'layout', 'home', 'podcasts', 'clutter']):
        theme = "Podcast & Audiobook Intrusion Crowding Out Music Discovery"
        root_cause = "Aggressive home screen promotion of non-music formats leaves minimal screen real estate for new music releases and local album discovery."
        user_intent = "Easily find and browse new music releases without layout clutter."
        user_segment = "Music-first power users and long-term Premium subscribers."
        emotion = "Annoyed"
        business_opportunity = "Enhance discovery of newly launched albums and reduce churn to music-only competitors."
        priority = "Medium"
        suggested_feature = "Add a dedicated 'Music Only' filter to the Home feed that swaps non-music recommendations for dynamic indie releases."
    else:
        kw_str = ", ".join(keywords[:3])
        theme = f"Discovery Friction: {kw_str.capitalize()}"
        root_cause = f"System recommendation biases or UI layout barriers blocking organic discovery of {kw_str} content."
        user_intent = f"Seamlessly discover and bookmark new tracks related to {kw_str}."
        user_segment = "Enthusiastic daily listeners."
        emotion = "Neutral"
        business_opportunity = "Drive meaningful discovery and prevent repetitive listening habits."
        priority = "Medium"
        suggested_feature = f"Introduce an AI-driven discovery card in search results for {kw_str}."
        
    return {
        "theme": theme,
        "root_cause": root_cause,
        "user_intent": user_intent,
        "user_segment": user_segment,
        "emotion": emotion,
        "business_opportunity": business_opportunity,
        "priority": priority,
        "suggested_feature": suggested_feature,
        "note": "Generated via local heuristic fallback (all API keys exhausted or rate-limited)."
    }

def run_gemini_query(prompt, text_to_hash):
    """
    Executes a query to the Gemini API, cycling through API keys and models on failure.
    Retries up to len(GEMINI_API_KEYS) * len(GEMINI_MODELS) times.
    """
    global _CURRENT_KEY_IDX, _CURRENT_MODEL_IDX
    
    total_keys = len(GEMINI_API_KEYS)
    total_models = len(GEMINI_MODELS)
    
    if total_keys == 0:
        add_log('AI', "No Gemini API keys configured in config.py.", 'WARNING')
        return None

    max_attempts = total_keys * 2
    
    for attempt in range(max_attempts):
        key = GEMINI_API_KEYS[_CURRENT_KEY_IDX].strip()
        model_name = GEMINI_MODELS[_CURRENT_MODEL_IDX]
        
        if not key or "YOUR_GEMINI_API_KEY" in key:
            add_log('AI', f"Skipping placeholder API Key at index {_CURRENT_KEY_IDX}.", 'WARNING')
            _CURRENT_KEY_IDX = (_CURRENT_KEY_IDX + 1) % total_keys
            continue
            
        try:
            add_log('AI', f"Attempting Gemini API call (Key Index: {_CURRENT_KEY_IDX}, Model: {model_name})...", 'INFO')
            
            genai.configure(api_key=key)
            model = genai.GenerativeModel(model_name)
            
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            
            response_text = response.text
            parsed_json = json.loads(response_text)
            add_log('AI', "Gemini API call successful.", 'INFO')
            return parsed_json
            
        except Exception as e:
            add_log('AI', f"API failure with Key index {_CURRENT_KEY_IDX}, Model {model_name}: {str(e)}", 'WARNING')
            _CURRENT_KEY_IDX = (_CURRENT_KEY_IDX + 1) % total_keys
            _CURRENT_MODEL_IDX = (_CURRENT_MODEL_IDX + 1) % total_models
            time.sleep(1)
            
    add_log('AI', "All Gemini API keys and models exhausted. Falling back to local heuristics.", 'ERROR')
    return None

def analyze_cluster_reviews(cluster_id, keywords, representatives):
    """
    Orchestrates the AI Analysis step for a cluster.
    Checks cache first, queries rotating Gemini if missing, and falls back if needed.
    """
    input_text = f"Cluster {cluster_id} Keywords: {', '.join(keywords)}\n"
    for i, rep in enumerate(representatives):
        input_text += f"Review {i+1}: {rep}\n"
        
    hash_key = get_hash(input_text)
    
    # 1. Check cache
    cached = get_cached_response(hash_key)
    if cached:
        add_log('AI', f"Cache hit for Cluster {cluster_id + 1}. Returning cached analysis.", 'INFO')
        save_analysis_to_db(cluster_id, cached)
        return cached
        
    # 2. Build Prompt
    prompt = f"""
You are a Senior Product Manager on the Growth Team at Spotify.
Spotify has successfully acquired millions of users and built one of the world's most sophisticated recommendation systems. However, a significant percentage of listening still comes from repeat playlists, familiar artists, and previously discovered tracks.
Spotify's strategic goal is to increase meaningful music discovery and reduce repetitive listening behavior.

Analyze this user review cluster through this strategic lens. Address the key fellowship research objectives:
1. Identify why users struggle to discover new music or why they fall back on repetitive listening.
2. Uncover the core frustrations with recommendation freshness (e.g., algorithmic bias, lack of variety).
3. Frame user intent as the discovery target or listening behavior they are attempting to achieve.
4. Pinpoint the root cause of repetitiveness (e.g., Smart Shuffle bias, Autoplay loops, stale Daily Mixes).
5. Outline concrete business opportunities (retention, session duration, premium value) and recommend a specific AI-native feature or algorithm update.

Keywords: {', '.join(keywords)}

Representative Reviews:
"""
    for i, rep in enumerate(representatives):
        prompt += f"{i+1}. \"{rep}\"\n"
        
    prompt += """
Based on these reviews, perform your PM analysis and return a valid JSON object matching the following structure exactly. Do not include markdown wraps or backticks. Return raw JSON.

{
  "theme": "Descriptive, short PM title of the feedback topic oriented around discovery vs. repetitiveness (e.g., 'Autoplay Loop Fatigue')",
  "root_cause": "The underlying recommendation system logic bias or UX friction driving repetitive listening and blocking discovery",
  "user_intent": "The music discovery target or listening behavior the user is trying to achieve",
  "user_segment": "The primary user segment or persona affected",
  "emotion": "The dominant user emotion (e.g., Frustrated, Disappointed, Bored, Satisfied)",
  "business_opportunity": "How solving this discovery friction increases active session length, reduces churn, or drives Premium value",
  "priority": "High / Medium / Low",
  "suggested_feature": "A concrete, AI-native product feature or algorithm update to foster discovery and reduce repeat behaviors"
}
"""

    # 3. Query Gemini
    result = run_gemini_query(prompt, hash_key)
    
    # 4. If query failed, generate mock fallback
    if not result:
        result = generate_fallback_analysis(cluster_id, keywords, representatives)
        
    # 5. Save to Cache and Active Database
    save_to_cache(hash_key, result)
    save_analysis_to_db(cluster_id, result)
    
    return result

def save_analysis_to_db(cluster_id, analysis_dict):
    """Saves the structured PM analysis dictionary to the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(
            """INSERT OR REPLACE INTO ai_analysis 
               (cluster_id, theme, root_cause, user_intent, user_segment, emotion, business_opportunity, priority, suggested_feature, raw_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                cluster_id,
                analysis_dict.get('theme', 'Unknown Theme'),
                analysis_dict.get('root_cause', 'Unknown Root Cause'),
                analysis_dict.get('user_intent', 'Unknown User Intent'),
                analysis_dict.get('user_segment', 'Unknown Segment'),
                analysis_dict.get('emotion', 'Neutral'),
                analysis_dict.get('business_opportunity', 'Unknown Opportunity'),
                analysis_dict.get('priority', 'Medium'),
                analysis_dict.get('suggested_feature', 'No feature proposed'),
                json.dumps(analysis_dict)
            )
        )
        conn.commit()
    except Exception as e:
        print(f"Failed to save AI analysis to DB: {e}")
    finally:
        conn.close()

def run_ai_analysis():
    """
    Iterates over all clusters, extracts representatives,
    and runs Gemini analysis on each.
    Queries database in memory first to prevent locks.
    """
    add_log('AI', "Starting AI Analysis pipeline...", 'INFO')
    
    # 1. Fetch cluster metadata in memory
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT cluster_id, name, keywords, size FROM cluster_metadata ORDER BY cluster_id ASC")
    clusters_rows = cursor.fetchall()
    
    if not clusters_rows:
        add_log('AI', "No cluster metadata found. Please run Local Analysis first.", 'WARNING')
        conn.close()
        return None
        
    # Convert rows to standard dictionaries
    clusters_data = []
    for crow in clusters_rows:
        cluster_id = crow['cluster_id']
        keywords = json.loads(crow['keywords'])
        
        # Fetch representative reviews inside short connection
        cursor.execute(
            "SELECT content FROM cleaned_reviews WHERE cluster_id = ? AND is_representative = 1",
            (cluster_id,)
        )
        representatives = [r['content'] for r in cursor.fetchall()]
        
        clusters_data.append({
            'cluster_id': cluster_id,
            'name': crow['name'],
            'keywords': keywords,
            'representatives': representatives
        })
        
    conn.close() # Close immediately!
    
    # 2. Iterate and perform AI query completely outside active DB connection
    results = {}
    for c in clusters_data:
        cluster_id = c['cluster_id']
        add_log('AI', f"Running AI Analysis for Cluster {cluster_id + 1} ({c['name']})...", 'INFO')
        analysis = analyze_cluster_reviews(cluster_id, c['keywords'], c['representatives'])
        results[cluster_id] = analysis
        
    add_log('AI', "AI Analysis pipeline complete.", 'INFO')
    return results
