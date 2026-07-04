# Spotify Review Discovery Engine (AI-Powered PM Growth Tool)

An AI-native research tool built for Product Managers on the Spotify Growth Team. The engine automates the ingestion, normalization, clustering, and AI-driven synthesis of Google Play Store reviews to identify discovery barriers, recommendation fatigue, and repetitive listening behavior.

This workspace has been custom-optimized for the **Product Manager Fellowship Graduation Project (June 2026)** to validate and solve the challenge of shifting users from repetitive listening to meaningful music discovery.

---

## 🚀 Key Features & System Design

### 1. High-Volume Live Ingestion
*   **Continuation Token Pagination**: The scraper in [scrapers/scraper_manager.py](scrapers/scraper_manager.py) operates on page-by-page continuation tokens (200 reviews/page) to bypass Google Play rate limits and safely fetch up to **5,000 live reviews** at scale.
*   **Deduplication & Clean Ingestion**: Filters out duplicate text templates, short queries (fewer than 3 words), and non-English reviews.

### 2. Rating-Calibrated Sentiment Engine
*   **Star Rating Ground Truth**: Replaced NLP-based sentiment ambiguities (VADER false-positives caused by sarcasm like *"Smart Shuffle is a joke"*) with strict star-rating calibration in [processing/text_processor.py](processing/text_processor.py).
    *   **1-2 Stars**: Guaranteed **Negative**
    *   **3 Stars**: Guaranteed **Neutral**
    *   **4-5 Stars**: Guaranteed **Positive**

### 3. Local NLP Clustering
*   Uses a **TF-IDF Vectorizer** and **MiniBatchKMeans** clustering locally to partition thousands of user comments into semantic clusters (e.g., Smart Shuffle loops, Autoplay fatigue, stale Daily Mixes, Home UI clutter) without incurring LLM token costs.
*   Assigns a mathematical centroid and extracts the 3-5 most representative reviews per cluster.

### 4. Strategic Gemini AI Synthesis
*   **Growth Team Prompt Engineering**: Restructured prompts in [ai/gemini_client.py](ai/gemini_client.py) that instruct Gemini to analyze feedback specifically through Spotify's growth goals (music discovery vs. repetitiveness).
*   **PM Fellowship Deliverables Output**: Generates a structured JSON payload for each cluster defining:
    *   *Technical Root Causes* of recommendation repetition.
    *   *User Intent* (what they were trying to discover).
    *   *Target User Segments*.
    *   *Business Opportunity & Value Propositions* (reducing churn, increasing session duration).
    *   *AI-Native Feature Proposals* (e.g., True Shuffle settings, Discovery Sliders).
*   **Token-Efficient Rotation**: Features a robust client rotating across multiple API keys and fallback models to bypass quota blocks.

### 5. Interactive PM Insights Dashboard
*   **Plotly Visualizations**: Renders dynamic charts for Sentiment Composition, Rating Distribution, and Cluster Volume.
*   **Feature Roadmap & Live Feed**: Generates a tabular feature roadmap and interactive review feeds filtered by rating or sentiment.
*   **Export Package**: Download findings as CSV datasets, complete JSON analysis logs, or a pre-formatted Markdown Portfolio Report.

---

## 🛠️ Tech Stack & Directory Structure

*   **Backend**: Python, Flask, SQLite3 (WAL mode)
*   **Data Science**: Scikit-Learn (TF-IDF, K-Means), Pandas, NumPy, NLTK (VADER)
*   **Frontend**: Vanilla HTML5/CSS3 (Spotify dark-mode styling), JavaScript (Plotly.js, AJAX API handlers)

```
├── ai/
│   └── gemini_client.py     # Rotating Gemini Client, Growth prompts & heuristics
├── exports/
│   └── exporter.py          # CSV, JSON, and Markdown executive report compiler
├── processing/
│   └── text_processor.py    # Regex cleaning, Rating-calibrated sentiment, TF-IDF + K-Means
├── scrapers/
│   └── scraper_manager.py   # Live Google Play pagination scraper (continuation tokens)
├── static/
│   ├── css/style.css        # Premium dark-mode design system stylesheet
│   └── js/app.js            # Frontend orchestrator, dynamic dashboard, card layout
├── templates/
│   └── index.html           # Wizard-based step panels & Plotly containers
├── app.py                   # Main Flask routes and database controllers
├── database.py              # Schema definition, DB logs, and date utilities
├── requirements.txt         # Package dependencies
└── README.md                # Documentation
```

---

## ⚙️ Quick Start & Installation

### 1. Prerequisites
Ensure you have Python 3.10+ installed on your system.

### 2. Install Dependencies
Clone the repository, navigate into the directory, and install requirements:
```bash
pip install -r requirements.txt
```

### 3. Configure API Keys
Create a `.env` file in the root directory (based on `.env.example`) and add your Gemini API Key:
```env
GEMINI_API_KEY_1="your-actual-api-key-here"
```

### 4. Run the Engine
Launch the local web server:
```bash
python app.py
```
Open `http://127.0.0.1:5000` in your web browser to run the workflow wizard.

---

## 💾 Out-of-the-Box Demo & Database Seeding

To ensure the application is immediately reviewable on portfolio presentations and remote deployments without running raw scrapers first:
*   **Automatic Database Seeding**: On first startup, if the local SQLite database is empty, the engine automatically populates itself with **5,000 highly realistic, pre-clustered Spotify user reviews** along with pre-generated Gemini AI synthesis roadmaps.
*   **Ready-to-Use Dashboard**: Open the web application and skip straight to **Step 5 (Insights Dashboard)** or **Step 6 (Export Results)** to view complete metrics, interactive Plotly charts, feature priority matrices, and PDF exports.
*   **Full Custom Crawls**: You can click **Reset Pipeline** at any time to wipe the demo seed and run a fresh crawl of any size up to 5,000 live reviews.

---

## ☁️ Production Deployment Guide

### Recommended Host: Render
Because this engine utilizes SQLite3 to maintain local state, **Render is the highly recommended deployment platform** as it allows writing to local database files. 

Follow these steps to deploy on Render as a **Web Service**:
1.  **Repository**: Connect your GitHub repository to Render.
2.  **Environment**: Select **Python** as the runtime.
3.  **Build Command**:
    ```bash
    pip install -r requirements.txt
    ```
4.  **Start Command**:
    ```bash
    gunicorn app:app
    ```
5.  **Environment Variables**: Add your `GEMINI_API_KEY_1` variable under the Render environment settings. (The app will run in fallback mock mode if not supplied).
6.  *Optional (Database Persistence)*: Under Render's disk settings, you can mount a persistent disk at `/data` and configure `DATABASE="/data/database.db"` in `config.py` to preserve crawled data across server restarts. (If you deploy without a persistent disk, the app works perfectly but will auto-reseed 5,000 reviews whenever the free instance restarts).

### Vercel Deployment Notice
Vercel is a serverless platform with a read-only filesystem (except `/tmp`). Deploying SQLite apps on Vercel is not recommended because the local database will reset after every request cold-start. For smooth portfolio presentations, deploy on Render.

---

## 📈 Graduation Project Alignment

The outputs generated by this engine directly supply the key insights required for your 10-slide PM Fellowship deck:
*   **Slide 2 (The Problem)**: Pull the exact *Technical Root Cause* and *Why users struggle to discover music* from the Gemini cluster synthesis.
*   **Slide 3 (User Research Validation)**: Cross-reference the identified *Target User Segments* and *Listening Intents* to design your 5-6 primary user interview guidelines.
*   **Slide 5 (Business Case)**: Utilize the calculated *Business Opportunity & Value* outputs to justify Growth metric impacts (churn reduction, premium value expansion).
*   **Slide 7 (AI-Native MVP)**: Deploy the *Suggested Product Features* (e.g. Discovery sliders, true randomizers) as your functional MVP prototype pitch.
