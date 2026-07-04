import json
import csv
import io
from database import get_db_connection, get_batch_date_range

def export_to_csv(batch=0):
    """
    Generates a CSV string containing all cleaned reviews for the active batch,
    their sentiments, cluster assignments, and theme names.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    start_date, end_date = get_batch_date_range(batch)
    
    # Query joined reviews and clusters
    query = """
        SELECT 
            cr.id AS review_id,
            cr.source,
            cr.content,
            cr.rating,
            cr.date,
            cr.sentiment,
            cr.sentiment_score,
            cr.cluster_id,
            cm.name AS cluster_name,
            ai.theme AS ai_theme,
            ai.priority AS ai_priority,
            cr.is_representative
        FROM cleaned_reviews cr
        LEFT JOIN cluster_metadata cm ON cr.cluster_id = cm.cluster_id
        LEFT JOIN ai_analysis ai ON cr.cluster_id = ai.cluster_id
    """
    
    if start_date and end_date:
        query += " WHERE cr.date >= ? AND cr.date <= ?"
        query += " ORDER BY cr.cluster_id ASC, cr.id ASC"
        cursor.execute(query, (start_date, end_date))
    else:
        query += " ORDER BY cr.cluster_id ASC, cr.id ASC"
        cursor.execute(query)
        
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        return ""
        
    output = io.StringIO()
    writer = csv.writer(output)
    
    # Write header
    writer.writerow([
        'Review ID', 'Source', 'Content', 'Rating', 'Date', 
        'Sentiment', 'Sentiment Score', 'Cluster ID', 'Cluster Name', 
        'AI Theme', 'AI Priority', 'Is Representative'
    ])
    
    # Write rows
    for r in rows:
        writer.writerow([
            r['review_id'],
            r['source'],
            r['content'],
            r['rating'] if r['rating'] is not None else 'N/A',
            r['date'],
            r['sentiment'],
            round(r['sentiment_score'], 3),
            r['cluster_id'] if r['cluster_id'] != -1 else 'Unclustered',
            r['cluster_name'] if r['cluster_name'] else 'Unclustered',
            r['ai_theme'] if r['ai_theme'] else 'N/A',
            r['ai_priority'] if r['ai_priority'] else 'N/A',
            'Yes' if r['is_representative'] == 1 else 'No'
        ])
        
    return output.getvalue()

def export_to_json(batch=0):
    """
    Generates a structured JSON string containing complete pipeline analysis details for the active batch:
    - Overview statistics (sentiment, source counts)
    - Detailed cluster lists with keywords, sizes, representatives, and AI analysis.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    start_date, end_date = get_batch_date_range(batch)
    
    where_str = ""
    params = []
    if start_date and end_date:
        where_str = " WHERE date >= ? AND date <= ?"
        params = [start_date, end_date]
        
    # 1. Total statistics
    cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews" + where_str, params)
    total_reviews = cursor.fetchone()['cnt']
    
    cursor.execute("SELECT source, COUNT(*) as cnt FROM cleaned_reviews" + where_str + " GROUP BY source", params)
    source_counts = {r['source']: r['cnt'] for r in cursor.fetchall()}
    
    cursor.execute("SELECT sentiment, COUNT(*) as cnt FROM cleaned_reviews" + where_str + " GROUP BY sentiment", params)
    sentiment_counts = {r['sentiment']: r['cnt'] for r in cursor.fetchall()}
    
    # 2. Clusters data
    cursor.execute("SELECT cluster_id, name, keywords, size FROM cluster_metadata ORDER BY cluster_id ASC")
    clusters = cursor.fetchall()
    
    cluster_list = []
    for c in clusters:
        cid = c['cluster_id']
        keywords = json.loads(c['keywords'])
        
        # Get AI analysis
        cursor.execute(
            "SELECT theme, root_cause, user_intent, user_segment, emotion, business_opportunity, priority, suggested_feature FROM ai_analysis WHERE cluster_id = ?",
            (cid,)
        )
        ai_row = cursor.fetchone()
        ai_data = dict(ai_row) if ai_row else None
        
        # Get representative reviews
        cursor.execute("SELECT content, rating, source FROM cleaned_reviews WHERE cluster_id = ? AND is_representative = 1", (cid,))
        reps = [dict(r) for r in cursor.fetchall()]
        
        # Get list of reviews in cluster (filtered by date if batch is selected)
        if start_date and end_date:
            cursor.execute("SELECT id, content, sentiment, source FROM cleaned_reviews WHERE cluster_id = ? AND date >= ? AND date <= ?", (cid, start_date, end_date))
        else:
            cursor.execute("SELECT id, content, sentiment, source FROM cleaned_reviews WHERE cluster_id = ?", (cid,))
        all_reviews = [dict(r) for r in cursor.fetchall()]
        
        cluster_list.append({
            'cluster_id': cid,
            'cluster_name': c['name'],
            'size': len(all_reviews),
            'keywords': keywords,
            'ai_insights': ai_data,
            'representatives': reps,
            'reviews': all_reviews
        })
        
    conn.close()
    
    export_data = {
        'metadata': {
            'generated_at': 'Just now',
            'active_batch': batch,
            'total_reviews_analyzed': total_reviews,
            'source_distribution': source_counts,
            'sentiment_distribution': sentiment_counts
        },
        'clusters': cluster_list
    }
    
    return json.dumps(export_data, indent=2)

def export_summary_report(batch=0):
    """
    Generates a beautifully styled Markdown report suitable for inclusion in
    a Product Manager portfolio or fellowship submission.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    
    start_date, end_date = get_batch_date_range(batch)
    
    where_str = ""
    params = []
    if start_date and end_date:
        where_str = " WHERE date >= ? AND date <= ?"
        params = [start_date, end_date]
        
    # Summary stats
    cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews" + where_str, params)
    total_reviews = cursor.fetchone()['cnt']
    
    cursor.execute("SELECT source, COUNT(*) as cnt FROM cleaned_reviews" + where_str + " GROUP BY source", params)
    source_counts = {r['source']: r['cnt'] for r in cursor.fetchall()}
    
    cursor.execute("SELECT sentiment, COUNT(*) as cnt FROM cleaned_reviews" + where_str + " GROUP BY sentiment", params)
    sentiment_counts = {r['sentiment']: r['cnt'] for r in cursor.fetchall()}
    
    report = []
    report.append("# Executive Product Insights Report: Spotify User Feedback")
    report.append("## AI-Powered Review Discovery Engine Analysis")
    if batch > 0:
        report.append(f"\n*Analysis Period: Batch {batch} ({start_date} to {end_date})*\n")
    else:
        report.append("\n*Analysis Period: Live Google Play Store Crawl*\n")
    report.append("*Prepared for: Spotify Product Management Fellowship*\n")
    report.append("---")
    report.append("### 1. Executive Summary")
    report.append(f"This report details the findings from an end-to-end review analysis pipeline run on **{total_reviews}** normalized Google Play user reviews. Using TF-IDF vectorization and K-Means clustering, the raw customer complaints and praises were grouped into topical clusters. Top representative reviews from each cluster were analyzed by Gemini AI to extract root causes, user intent, emotions, and strategic product recommendations.")
    
    report.append("\n**Dataset Composition:**")
    for src, count in source_counts.items():
        pct = (count / total_reviews) * 100 if total_reviews else 0
        report.append(f"- **{src}**: {count} reviews ({pct:.1f}%)")
        
    report.append("\n**Sentiment Profile:**")
    for sent, count in sentiment_counts.items():
        pct = (count / total_reviews) * 100 if total_reviews else 0
        report.append(f"- **{sent}**: {count} reviews ({pct:.1f}%)")
        
    report.append("\n---")
    report.append("### 2. Feature Priority Matrix")
    report.append("Below is the prioritized action roadmap based on cluster volume and AI-assessed severity:")
    report.append("\n| Cluster | Theme Title | Size | Priority | Core Suggested Product Feature |")
    report.append("| --- | --- | --- | --- | --- |")
    
    # Fetch clusters and AI details
    query = """
        SELECT 
            cm.cluster_id,
            cm.name,
            cm.size,
            ai.theme,
            ai.priority,
            ai.suggested_feature
        FROM cluster_metadata cm
        LEFT JOIN ai_analysis ai ON cm.cluster_id = ai.cluster_id
        ORDER BY 
            CASE ai.priority 
                WHEN 'High' THEN 1 
                WHEN 'Medium' THEN 2 
                WHEN 'Low' THEN 3 
                ELSE 4 
            END ASC, 
            cm.size DESC
    """
    cursor.execute(query)
    clusters = cursor.fetchall()
    
    for c in clusters:
        theme = c['theme'] if c['theme'] else f"Cluster {c['cluster_id'] + 1}"
        priority = c['priority'] if c['priority'] else 'N/A'
        feature = c['suggested_feature'] if c['suggested_feature'] else 'N/A'
        
        # Calculate cluster size specific to batch if batch is selected
        if start_date and end_date:
            cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews WHERE cluster_id = ? AND date >= ? AND date <= ?", (c['cluster_id'], start_date, end_date))
            c_size = cursor.fetchone()['cnt']
        else:
            c_size = c['size']
            
        report.append(f"| {c['cluster_id'] + 1} | **{theme}** | {c_size} | **{priority}** | {feature} |")
        
    report.append("\n---")
    report.append("### 3. Detailed Cluster Deep-Dive")
    
    # Deep dive for each
    query_details = """
        SELECT 
            cm.cluster_id,
            cm.keywords,
            cm.size,
            ai.theme,
            ai.root_cause,
            ai.user_intent,
            ai.user_segment,
            ai.emotion,
            ai.business_opportunity,
            ai.priority,
            ai.suggested_feature
        FROM cluster_metadata cm
        LEFT JOIN ai_analysis ai ON cm.cluster_id = ai.cluster_id
        ORDER BY cm.cluster_id ASC
    """
    cursor.execute(query_details)
    detailed_clusters = cursor.fetchall()
    
    for dc in detailed_clusters:
        cid = dc['cluster_id']
        theme = dc['theme'] if dc['theme'] else f"Cluster {cid + 1}"
        keywords = ", ".join(json.loads(dc['keywords']))
        
        if start_date and end_date:
            cursor.execute("SELECT COUNT(*) as cnt FROM cleaned_reviews WHERE cluster_id = ? AND date >= ? AND date <= ?", (cid, start_date, end_date))
            c_size = cursor.fetchone()['cnt']
        else:
            c_size = dc['size']
            
        report.append(f"\n#### Theme {cid + 1}: {theme} (Size: {c_size} reviews)")
        report.append(f"- **Top Keywords**: `{keywords}`")
        report.append(f"- **Assessed Priority**: **{dc['priority'] or 'Medium'}**")
        report.append(f"- **Dominant User Emotion**: *{dc['emotion'] or 'Neutral'}*")
        report.append(f"- **User Segment Affected**: {dc['user_segment'] or 'All music listeners'}")
        report.append(f"- **User Intent**: {dc['user_intent'] or 'N/A'}")
        report.append(f"- **Technical Root Cause**: {dc['root_cause'] or 'N/A'}")
        report.append(f"- **Strategic Business Opportunity**: {dc['business_opportunity'] or 'N/A'}")
        report.append(f"- **Suggested Product Feature**: *{dc['suggested_feature'] or 'N/A'}*")
        
        # Display 2 representative reviews
        cursor.execute("SELECT content, source FROM cleaned_reviews WHERE cluster_id = ? AND is_representative = 1 LIMIT 2", (cid,))
        reps = cursor.fetchall()
        if reps:
            report.append("\n**Representative User Quotes:**")
            for rep in reps:
                report.append(f'> "{rep["content"]}" — *(Source: {rep["source"]})*')
        report.append("\n---")
        
    report.append("\n### 4. Technical Appendix & Methodology")
    report.append("- **NLP Preprocessing**: Lowercasing, punctuation stripping, word length thresholds, and regex-based ASCII/English verification.")
    report.append("- **Vectorization**: TF-IDF (Term Frequency-Inverse Document Frequency) mapping raw text to a 1,000-dimensional matrix, removing English stopwords.")
    report.append("- **Clustering**: K-Means clustering algorithm ($k$-centroids) initialized with random seed ($k$-means++) for stability, run for 10 iterations to cluster review vectors.")
    report.append("- **Sampling**: Representative reviews identified using minimum Euclidean distance to cluster centroids.")
    report.append("- **AI Synthesis**: Large Language Model (Google Gemini API) utilized in a token-efficient manner, receiving only sampled representatives instead of the entire corpus.")
    
    conn.close()
    return "\n".join(report)

