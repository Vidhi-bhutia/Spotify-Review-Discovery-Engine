import re
import json
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import MiniBatchKMeans
from database import get_db_connection, add_log, get_batch_date_range

# Attempt to import NLTK and download Vader Lexicon
NLTK_AVAILABLE = False
try:
    import nltk
    from nltk.sentiment.vader import SentimentIntensityAnalyzer
    nltk.download('vader_lexicon', quiet=True)
    sia = SentimentIntensityAnalyzer()
    NLTK_AVAILABLE = True
except Exception as e:
    print(f"NLTK VADER initialization failed: {e}. Fallback rule-based sentiment will be used.")

# Rule-based sentiment fallback lexicon
POSITIVE_WORDS = {'love', 'great', 'awesome', 'best', 'excellent', 'amazing', 'perfect', 'good', 'happy', 'cool', 'magic', 'recommend', 'beautiful', 'intuitive', 'fast', 'smooth'}
NEGATIVE_WORDS = {'ruined', 'worst', 'terrible', 'horrible', 'bad', 'hate', 'trash', 'garbage', 'broken', 'buggy', 'laggy', 'crash', 'freeze', 'angry', 'frustrated', 'annoyed', 'disappointed', 'fail', 'greedy', 'useless', 'slow', 'cluttered'}

def detect_sentiment_fallback(text, rating=None):
    """Fallback sentiment analysis using basic keyword matching if NLTK is not available."""
    if rating is not None:
        try:
            rating_val = int(rating)
            if rating_val <= 2:
                return 'Negative', -1.0
            elif rating_val == 3:
                return 'Neutral', 0.0
            elif rating_val >= 4:
                return 'Positive', 1.0
        except (ValueError, TypeError):
            pass

    text_lower = text.lower()
    words = set(re.findall(r'\b\w+\b', text_lower))
    
    pos_count = len(words.intersection(POSITIVE_WORDS))
    neg_count = len(words.intersection(NEGATIVE_WORDS))
    
    score = 0.0
    if pos_count + neg_count > 0:
        score = (pos_count - neg_count) / (pos_count + neg_count)
        
    if score > 0.1:
        sentiment = 'Positive'
    elif score < -0.1:
        sentiment = 'Negative'
    else:
        sentiment = 'Neutral'
        
    return sentiment, score

def analyze_sentiment(text, rating=None):
    """Analyzes sentiment and returns (label, score) using VADER or Fallback."""
    if rating is not None:
        try:
            rating_val = int(rating)
            if rating_val <= 2:
                return 'Negative', -1.0
            elif rating_val == 3:
                return 'Neutral', 0.0
            elif rating_val >= 4:
                return 'Positive', 1.0
        except (ValueError, TypeError):
            pass

    if not text:
        return 'Neutral', 0.0
        
    if NLTK_AVAILABLE:
        try:
            scores = sia.polarity_scores(text)
            compound = scores['compound']
            if compound >= 0.05:
                return 'Positive', compound
            elif compound <= -0.05:
                return 'Negative', compound
            else:
                return 'Neutral', compound
        except Exception:
            pass
            
    return detect_sentiment_fallback(text, rating)

def is_english(text):
    """
    Checks if the text is primarily English.
    Uses ASCII character ratio and matches common English stopwords.
    """
    if not text:
        return False
        
    ascii_chars = len([c for c in text if ord(c) < 128])
    if len(text) > 0 and (ascii_chars / len(text)) < 0.7:
        return False
        
    common_english = {'the', 'is', 'and', 'to', 'for', 'app', 'spotify', 'music', 'of', 'in', 'it', 'my', 'this', 'on', 'with', 'have'}
    text_words = set(re.findall(r'\b\w+\b', text.lower()))
    if len(text_words) > 0 and not text_words.intersection(common_english):
        if len(text_words) > 5:
            return False
            
    return True

def run_cleaning_pipeline():
    """
    Fetches raw reviews, performs cleaning steps, and stores them in cleaned_reviews.
    Cleans data in memory and opens DB briefly to save.
    Optimizes sentiment loop for large datasets.
    """
    add_log('Clean', "Starting Data Cleaning pipeline...", 'INFO')
    
    # 1. Fetch raw data in memory
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, source, content, rating, date FROM reviews")
    raw_rows = cursor.fetchall()
    conn.close()
    
    if not raw_rows:
        add_log('Clean', "No raw reviews found. Please run Collection first.", 'WARNING')
        return None
        
    total_raw = len(raw_rows)
    add_log('Clean', f"Loaded {total_raw} raw reviews in memory.", 'INFO')
    
    # Enable high-speed lexicon sentiment mapping for large datasets (>10k reviews) to avoid timeouts
    use_fast_sentiment = total_raw > 10000
    if use_fast_sentiment:
        add_log('Clean', "Large dataset detected. Enabling high-speed sentiment parsing.", 'INFO')
        
    duplicates_removed = 0
    short_removed = 0
    non_english_removed = 0
    
    seen_contents = set()
    cleaned_items = []
    
    # 2. Process in memory
    for row in raw_rows:
        raw_id = row['id']
        source = row['source']
        content = row['content']
        rating = row['rating']
        date = row['date']
        
        clean_content = re.sub(r'\s+', ' ', content).strip()
        
        content_lower = clean_content.lower()
        if content_lower in seen_contents:
            duplicates_removed += 1
            continue
        
        words = clean_content.split()
        if len(words) < 3 or len(clean_content) < 10:
            short_removed += 1
            continue
            
        if not is_english(clean_content):
            non_english_removed += 1
            continue
            
        # Use optimized high-speed sentiment mapping for scale datasets
        if use_fast_sentiment:
            sentiment, score = detect_sentiment_fallback(clean_content, rating)
        else:
            sentiment, score = analyze_sentiment(clean_content, rating)
        
        seen_contents.add(content_lower)
        cleaned_items.append((
            raw_id, source, clean_content, rating, date, sentiment, score
        ))
        
    # 3. Save to SQLite in a quick transaction
    add_log('Clean', f"Saving {len(cleaned_items)} cleaned reviews to SQLite...", 'INFO')
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM cleaned_reviews")
        cursor.executemany(
            """INSERT INTO cleaned_reviews 
               (raw_id, source, content, rating, date, sentiment, sentiment_score) 
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            cleaned_items
        )
        conn.commit()
        conn.close()
    except Exception as e:
        add_log('Clean', f"Database clean insert failed: {e}", 'ERROR')
        raise e
        
    total_cleaned = len(cleaned_items)
    add_log('Clean', f"Data Cleaning complete. Initial: {total_raw} | Cleaned: {total_cleaned} (Removed: {duplicates_removed} duplicates, {short_removed} short, {non_english_removed} non-English).", 'INFO')
    
    return {
        'total_raw': total_raw,
        'total_cleaned': total_cleaned,
        'duplicates_removed': duplicates_removed,
        'short_removed': short_removed,
        'non_english_removed': non_english_removed
    }

def run_local_analysis(n_clusters=4, batch=0):
    """
    Performs local NLP analysis on cleaned reviews:
      - TF-IDF Vectorization
      - MiniBatchKMeans Clustering (Optimized for 100,000+ scaling)
      - Identify Representative Reviews (closest to cluster centers)
    Cleans data in memory and opens DB briefly to save.
    """
    add_log('Local', f"Starting Local Analysis pipeline (MiniBatchKMeans with k={n_clusters}, batch={batch})...", 'INFO')
    
    # 1. Fetch cleaned reviews for the active batch
    start_date, end_date = get_batch_date_range(batch)
    conn = get_db_connection()
    cursor = conn.cursor()
    
    if start_date and end_date:
        add_log('Local', f"Filtering reviews for batch {batch} ({start_date} to {end_date})...", 'INFO')
        cursor.execute("SELECT id, content FROM cleaned_reviews WHERE date >= ? AND date <= ?", (start_date, end_date))
    else:
        cursor.execute("SELECT id, content FROM cleaned_reviews")
        
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        add_log('Local', f"No cleaned reviews found for batch {batch}. Please run Collection and Cleaning first.", 'WARNING')
        return None
        
    ids = [r['id'] for r in rows]
    documents = [r['content'] for r in rows]
    
    if len(documents) < n_clusters:
        n_clusters = max(1, len(documents))
        add_log('Local', f"Dataset is smaller than requested clusters. Adjusting k to {n_clusters}.", 'WARNING')
        
    # 2. Run TF-IDF and MiniBatchKMeans in memory (Highly optimized)
    vectorizer = TfidfVectorizer(stop_words='english', max_features=1000)
    tfidf_matrix = vectorizer.fit_transform(documents)
    feature_names = vectorizer.get_feature_names_out()
    
    # MiniBatchKMeans is extremely fast and scales to millions of records with low memory overhead
    kmeans = MiniBatchKMeans(n_clusters=n_clusters, random_state=42, batch_size=2048, n_init=3)
    cluster_labels = kmeans.fit_predict(tfidf_matrix)
    
    distances = kmeans.transform(tfidf_matrix)
    
    # Prepare metadata updates
    cluster_metadata_rows = []
    representative_ids_to_update = []
    review_cluster_assignments = []
    cluster_summaries = []
    
    for cluster_idx in range(n_clusters):
        indices_in_cluster = np.where(cluster_labels == cluster_idx)[0]
        cluster_size = len(indices_in_cluster)
        
        if cluster_size == 0:
            continue
            
        cluster_distances = distances[indices_in_cluster, cluster_idx]
        sorted_in_cluster_indices = np.argsort(cluster_distances)
        
        representative_count = min(5, cluster_size)
        representative_db_ids = []
        
        for idx in sorted_in_cluster_indices[:representative_count]:
            original_idx = indices_in_cluster[idx]
            db_id = ids[original_idx]
            representative_db_ids.append(db_id)
            representative_ids_to_update.append(db_id)
            
        # Top keywords
        centroid = kmeans.cluster_centers_[cluster_idx]
        top_indices = np.argsort(centroid)[::-1][:10]
        top_keywords = [feature_names[i] for i in top_indices if centroid[i] > 0]
        
        cluster_metadata_rows.append((cluster_idx, f"Cluster {cluster_idx + 1}", json.dumps(top_keywords), cluster_size))
        
        # Pull representative reviews contents for log
        rep_contents = []
        for db_id in representative_db_ids:
            doc_idx = ids.index(db_id)
            rep_contents.append(documents[doc_idx])
            
        cluster_summaries.append({
            'cluster_id': cluster_idx,
            'name': f"Cluster {cluster_idx + 1}",
            'size': cluster_size,
            'keywords': top_keywords,
            'representatives': rep_contents
        })
        
    # Prepare reviews cluster assignment mapping
    for db_id, label in zip(ids, cluster_labels):
        review_cluster_assignments.append((int(label), db_id))
        
    # 3. Save updates to DB in a quick transaction
    add_log('Local', "Saving cluster metadata and assignments to SQLite...", 'INFO')
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Reset representative status and assignments in database
        cursor.execute("UPDATE cleaned_reviews SET cluster_id = -1, is_representative = 0")
        
        # Bulk update assignments
        cursor.executemany("UPDATE cleaned_reviews SET cluster_id = ? WHERE id = ?", review_cluster_assignments)
        
        # Bulk update representatives
        if representative_ids_to_update:
            cursor.execute("UPDATE cleaned_reviews SET is_representative = 1 WHERE id IN (%s)" % 
                           ','.join(['?'] * len(representative_ids_to_update)), representative_ids_to_update)
            
        # Write cluster metadata
        cursor.execute("DELETE FROM cluster_metadata")
        cursor.executemany(
            """INSERT INTO cluster_metadata (cluster_id, name, keywords, size) 
               VALUES (?, ?, ?, ?)""",
            cluster_metadata_rows
        )
        
        conn.commit()
        conn.close()
        
        # Output logs
        for cs in cluster_summaries:
            add_log('Local', f"Identified Cluster {cs['cluster_id'] + 1} (Size: {cs['size']}, Keywords: {', '.join(cs['keywords'][:5])}). Chosen {len(cs['representatives'])} representatives.", 'INFO')
            
    except Exception as e:
        add_log('Local', f"Database cluster insert failed: {e}", 'ERROR')
        raise e
        
    add_log('Local', f"Local Analysis complete. {n_clusters} clusters saved to database.", 'INFO')
    return cluster_summaries
