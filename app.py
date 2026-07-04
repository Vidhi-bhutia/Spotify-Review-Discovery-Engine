from flask import Flask, render_template, jsonify, request, Response, send_file
import os
import json
import io
from config import DATABASE, GEMINI_API_KEYS
from database import init_db, get_db_connection, add_log, get_logs, clear_logs, clear_reviews_and_analysis, get_batch_date_range
from scrapers.scraper_manager import run_collection
from processing.text_processor import run_cleaning_pipeline, run_local_analysis
from ai.gemini_client import run_ai_analysis
from exports.exporter import export_to_csv, export_to_json, export_summary_report

app = Flask(__name__)
app.config.from_pyfile('config.py')

# Ensure directories exist
os.makedirs(os.path.join(app.root_path, 'templates'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static', 'css'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'static', 'js'), exist_ok=True)
os.makedirs(os.path.join(app.root_path, 'exports'), exist_ok=True)

# Initialize database
init_db()

@app.route('/')
def index():
    """Serves the main single-page wizard interface."""
    # Check if API Keys are populated (to display warning badges if they are placeholders)
    active_keys = [k for k in GEMINI_API_KEYS if k and "YOUR_GEMINI_API_KEY" not in k]
    has_active_keys = len(active_keys) > 0
    return render_template('index.html', has_active_keys=has_active_keys, key_count=len(active_keys))

@app.route('/api/status', methods=['GET'])
def get_status():
    """Checks the status of the pipeline by counting records in tables."""
    batch = request.args.get('batch', 0, type=int)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) as cnt FROM reviews")
    raw_count = cursor.fetchone()['cnt']
    
    cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews")
    cleaned_count = cursor.fetchone()['cnt']
    
    start_date, end_date = get_batch_date_range(batch)
    if start_date and end_date:
        cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews WHERE date >= ? AND date <= ?", (start_date, end_date))
        batch_cleaned_count = cursor.fetchone()['cnt']
    else:
        batch_cleaned_count = cleaned_count
        
    cursor.execute("SELECT COUNT(*) as cnt FROM cluster_metadata")
    cluster_count = cursor.fetchone()['cnt']
    
    cursor.execute("SELECT COUNT(*) as cnt FROM ai_analysis")
    ai_count = cursor.fetchone()['cnt']
    
    conn.close()
    
    # Infer active step
    step = 1
    if raw_count > 0:
        step = 2
    if cleaned_count > 0:
        step = 3
    if cluster_count > 0:
        step = 4
    if ai_count > 0:
        step = 6
        
    return jsonify({
        'raw_count': raw_count,
        'cleaned_count': cleaned_count,
        'batch_cleaned_count': batch_cleaned_count,
        'cluster_count': cluster_count,
        'ai_count': ai_count,
        'current_step': step
    })

@app.route('/api/logs', methods=['GET'])
def fetch_logs():
    """Fetches database logs to feed the UI console."""
    limit = request.args.get('limit', 100, type=int)
    return jsonify(get_logs(limit))

@app.route('/api/reset', methods=['POST'])
def reset_pipeline():
    """Resets the review dataset and AI results to restart the pipeline."""
    try:
        clear_reviews_and_analysis()
        clear_logs()
        add_log('System', "Database and logs cleared. Pipeline reset.", 'INFO')
        return jsonify({'status': 'success', 'message': 'Pipeline reset successful.'})
    except Exception as e:
        add_log('System', f"Reset failed: {str(e)}", 'ERROR')
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/check-cache', methods=['GET'])
def check_cache():
    """Checks if there is recent review data in the database (less than 24 hours old)."""
    import datetime
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) as count, MAX(created_at) as last_time FROM reviews")
        row = cursor.fetchone()
        conn.close()
        
        count = row['count']
        last_time = row['last_time']
        
        if count > 0 and last_time:
            try:
                # Trim trailing milliseconds if present
                clean_time_str = last_time.split('.')[0] if '.' in last_time else last_time
                last_dt = datetime.datetime.strptime(clean_time_str, "%Y-%m-%d %H:%M:%S")
                # Parse in UTC
                now_dt = datetime.datetime.utcnow()
                diff_hours = (now_dt - last_dt).total_seconds() / 3600.0
                
                if diff_hours < 24.0:
                    return jsonify({
                        'cache_available': True,
                        'timestamp': last_time,
                        'count': count,
                        'hours_old': round(diff_hours, 1)
                    })
            except Exception as dt_err:
                add_log('System', f"Cache datetime parse failure: {dt_err}", 'WARNING')
                
        return jsonify({'cache_available': False})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/fetch-reviews', methods=['POST'])
def collect_reviews():
    """Triggers the Review Collection step."""
    try:
        data = request.json or {}
        count = data.get('count_per_source', 30)
        use_cache = data.get('use_cache', False)
        
        # If cache is active and available, reuse the database instead of rescraping
        if use_cache:
            conn = get_db_connection()
            cursor = conn.cursor()
            # Clean up any non-Google Play records if they exist
            cursor.execute("DELETE FROM reviews WHERE source != 'Google Play'")
            cursor.execute("DELETE FROM cleaned_reviews WHERE source != 'Google Play'")
            conn.commit()
            
            cursor.execute("SELECT source, COUNT(*) as cnt FROM reviews WHERE source = 'Google Play'")
            row = cursor.fetchone()
            conn.close()
            
            if row and row['cnt'] > 0:
                counts = {"Google Play": row['cnt']}
                strategy_stats = {
                    "Google Play": {
                        "strategy": "Cached Database (Reused)",
                        "status": "Success",
                        "collected": row['cnt'],
                        "time_taken": 0.05,
                        "retries": 0
                    }
                }
                add_log('Collect', f"Reused cached review dataset containing {row['cnt']} reviews.", 'INFO')
                return jsonify({
                    'status': 'success',
                    'counts': counts,
                    'total': row['cnt'],
                    'strategies': strategy_stats
                })
        
        # Fresh crawl
        clear_reviews_and_analysis()
        counts, strategy_stats = run_collection(target_count_per_source=count)
        return jsonify({
            'status': 'success',
            'counts': counts,
            'total': sum(counts.values()),
            'strategies': strategy_stats
        })
    except Exception as e:
        add_log('Collect', f"Collection failed: {str(e)}", 'ERROR')
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/clean', methods=['POST'])
def clean_reviews():
    """Triggers the Data Cleaning step."""
    try:
        stats = run_cleaning_pipeline()
        if stats is None:
            return jsonify({'status': 'error', 'message': 'No raw reviews to clean. Run Collection first.'}), 400
        return jsonify({
            'status': 'success',
            'stats': stats
        })
    except Exception as e:
        add_log('Clean', f"Cleaning failed: {str(e)}", 'ERROR')
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/local-analysis', methods=['POST'])
def local_analysis():
    """Triggers TF-IDF vectorization and K-Means clustering."""
    try:
        data = request.json or {}
        n_clusters = data.get('n_clusters', 4)
        batch = data.get('batch', 0)
        
        clusters = run_local_analysis(n_clusters=n_clusters, batch=batch)
        if clusters is None:
            return jsonify({'status': 'error', 'message': 'No cleaned reviews found. Run Cleaning first.'}), 400
            
        return jsonify({
            'status': 'success',
            'clusters': clusters
        })
    except Exception as e:
        add_log('Local', f"Local analysis failed: {str(e)}", 'ERROR')
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/ai-analysis', methods=['POST'])
def ai_analysis():
    """Triggers the token-efficient Gemini analysis for each cluster center."""
    try:
        results = run_ai_analysis()
        if results is None:
            return jsonify({'status': 'error', 'message': 'No clusters found. Run Local Analysis first.'}), 400
            
        return jsonify({
            'status': 'success',
            'results': results
        })
    except Exception as e:
        add_log('AI', f"AI analysis failed: {str(e)}", 'ERROR')
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/dashboard', methods=['GET'])
def dashboard_data():
    """
    Returns aggregated metrics and lists filtered by source and sentiment
    for feeding the Plotly charts and insight cards.
    """
    rating_filter = request.args.get('rating', '')
    sentiment_filter = request.args.get('sentiment', '')
    batch_filter = request.args.get('batch', 0, type=int)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 1. Base query for active reviews list
    where_clauses = []
    params = []
    if rating_filter:
        where_clauses.append("cr.rating = ?")
        params.append(int(rating_filter))
    if sentiment_filter:
        where_clauses.append("cr.sentiment = ?")
        params.append(sentiment_filter)
        
    start_date, end_date = get_batch_date_range(batch_filter)
    if start_date and end_date:
        where_clauses.append("cr.date >= ?")
        params.append(start_date)
        where_clauses.append("cr.date <= ?")
        params.append(end_date)
        
    where_str = "WHERE " + " AND ".join(where_clauses) if where_clauses else ""
    
    # 2. Total reviews analyzed count
    cursor.execute(f"SELECT COUNT(*) as cnt FROM cleaned_reviews cr {where_str}", params)
    total_reviews = cursor.fetchone()['cnt']
    
    # 3. Rating distribution
    cursor.execute(f"SELECT cr.rating, COUNT(*) as cnt FROM cleaned_reviews cr {where_str} GROUP BY cr.rating", params)
    rating_dist = {str(r['rating']): r['cnt'] for r in cursor.fetchall() if r['rating'] is not None}
    
    # 4. Sentiment distribution
    cursor.execute(f"SELECT cr.sentiment, COUNT(*) as cnt FROM cleaned_reviews cr {where_str} GROUP BY cr.sentiment", params)
    sentiment_dist = {r['sentiment']: r['cnt'] for r in cursor.fetchall()}
    
    # 5. Cluster distribution (sizes of clusters after filtering)
    cursor.execute(f"""
        SELECT cr.cluster_id, cm.name as cluster_name, COUNT(*) as cnt 
        FROM cleaned_reviews cr 
        LEFT JOIN cluster_metadata cm ON cr.cluster_id = cm.cluster_id
        {where_str} 
        GROUP BY cr.cluster_id
    """, params)
    cluster_dist = {r['cluster_name'] or f"Cluster {r['cluster_id']+1}": r['cnt'] for r in cursor.fetchall() if r['cluster_id'] != -1}
    
    # 6. Structured AI Insights (themes, root causes, priorities)
    cursor.execute("""
        SELECT 
            cm.cluster_id,
            cm.name as cluster_name,
            cm.size as cluster_size,
            ai.theme,
            ai.root_cause,
            ai.user_intent,
            ai.user_segment,
            ai.emotion,
            ai.business_opportunity,
            ai.priority,
            ai.suggested_feature
        FROM cluster_metadata cm
        JOIN ai_analysis ai ON cm.cluster_id = ai.cluster_id
        ORDER BY cm.cluster_id ASC
    """)
    ai_insights = [dict(r) for r in cursor.fetchall()]
    
    # 7. Sample reviews matching filter
    cursor.execute(f"""
        SELECT cr.content, cr.source, cr.rating, cr.sentiment, cm.name as cluster_name, ai.theme as cluster_theme
        FROM cleaned_reviews cr
        LEFT JOIN cluster_metadata cm ON cr.cluster_id = cm.cluster_id
        LEFT JOIN ai_analysis ai ON cr.cluster_id = ai.cluster_id
        {where_str}
        ORDER BY cr.id DESC LIMIT 15
    """, params)
    sample_reviews = [dict(r) for r in cursor.fetchall()]
    
    conn.close()
    
    return jsonify({
        'total_reviews': total_reviews,
        'rating_distribution': rating_dist,
        'sentiment_distribution': sentiment_dist,
        'cluster_distribution': cluster_dist,
        'ai_insights': ai_insights,
        'sample_reviews': sample_reviews
    })

@app.route('/api/export/csv', methods=['GET'])
def download_csv():
    """Downloads the review analysis dataset as CSV."""
    batch = request.args.get('batch', 0, type=int)
    csv_content = export_to_csv(batch=batch)
    if not csv_content:
        return "No data available to export. Please run the pipeline first.", 400
        
    return Response(
        csv_content,
        mimetype="text/csv",
        headers={"Content-disposition": "attachment; filename=spotify_review_analysis.csv"}
    )

@app.route('/api/export/json', methods=['GET'])
def download_json():
    """Downloads the full analysis package as JSON."""
    batch = request.args.get('batch', 0, type=int)
    json_content = export_to_json(batch=batch)
    return Response(
        json_content,
        mimetype="application/json",
        headers={"Content-disposition": "attachment; filename=spotify_review_analysis.json"}
    )

@app.route('/api/export/report', methods=['GET'])
def download_report():
    """Downloads the markdown executive summary report."""
    batch = request.args.get('batch', 0, type=int)
    report_content = export_summary_report(batch=batch)
    return Response(
        report_content,
        mimetype="text/markdown",
        headers={"Content-disposition": "attachment; filename=spotify_pm_insights_report.md"}
    )

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
