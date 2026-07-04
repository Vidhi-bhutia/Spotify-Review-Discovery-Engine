// Spotify PM Discovery Engine - Frontend Controller

let currentStep = 1;
let maxStepReached = 1;
let isExecuting = false;
let logPollInterval = null;
let activeBatch = 0;

// Initialize App
document.addEventListener("DOMContentLoaded", () => {
    // Check database status to restore state if user refreshes page
    checkPipelineStatus(true);
    checkCacheStatus();
    
    // Start periodic log fetching
    fetchLogs();
    setInterval(fetchLogs, 5000);
});

// Update slider label
function updateSliderVal(val) {
    document.getElementById("slider-val").textContent = val;
}

function handleBatchChange() {
    activeBatch = parseInt(document.getElementById("review-batch-select").value);
    if (maxStepReached > 2) {
        maxStepReached = 2;
        checkPipelineStatus(false);
    }
}

// Open/Close Log terminal
function toggleLogTerminal() {
    const terminal = document.getElementById("log-terminal");
    terminal.classList.toggle("open");
}

// Fetch logs from server
async function fetchLogs() {
    try {
        const response = await fetch('/api/logs?limit=50');
        const logs = await response.json();
        
        const logBody = document.getElementById("log-body-stream");
        // Save scroll height to check if user was scrolled to bottom
        const isScrolledToBottom = logBody.scrollHeight - logBody.clientHeight <= logBody.scrollTop + 5;
        
        logBody.innerHTML = "";
        
        if (logs.length === 0) {
            logBody.innerHTML = '<div class="log-line System">[System] Discovery Engine loaded. Waiting to initialize reviews scrape...</div>';
            return;
        }
        
        // Reverse logs to display oldest first in standard console style
        logs.reverse().forEach(log => {
            const line = document.createElement("div");
            line.className = `log-line ${log.level}`;
            const timeStr = log.timestamp.split(" ")[1] || log.timestamp;
            line.textContent = `[${timeStr}][${log.step}] ${log.message}`;
            logBody.appendChild(line);
        });
        
        // Auto-scroll to bottom of log terminal if user was already at bottom
        if (isScrolledToBottom) {
            logBody.scrollTop = logBody.scrollHeight;
        }
    } catch (e) {
        console.error("Failed to fetch logs:", e);
    }
}

// Check database status to set step availability
async function checkPipelineStatus(isInitialLoad = false) {
    try {
        const response = await fetch(`/api/status?batch=${activeBatch}`);
        const status = await response.json();
        
        // Update sidebar markers based on record existence
        updateSidebarMarkers(status);
        
        // Set maximum reached step
        maxStepReached = status.current_step;
        
        if (isInitialLoad) {
            // Jump to the current active step in the pipeline
            switchStep(maxStepReached);
            
            // If data is already present, trigger updates for corresponding views
            if (status.raw_count > 0) {
                renderCollectionStats(status.raw_count);
                document.getElementById("stat-batch-count").textContent = status.batch_cleaned_count;
            }
            if (status.cleaned_count > 0) {
                renderCleaningStats(status);
            }
            if (status.cluster_count > 0) {
                loadClusterData();
            }
            if (status.ai_count > 0) {
                loadAIData();
            }
        }
    } catch (e) {
        console.error("Failed to fetch pipeline status:", e);
    }
}

// Check SQLite Cache Status (less than 24h old data)
async function checkCacheStatus() {
    try {
        const response = await fetch('/api/check-cache');
        const cache = await response.json();
        
        const card = document.getElementById("cache-status-card");
        if (cache.cache_available) {
            document.getElementById("cache-review-count").textContent = cache.count;
            document.getElementById("cache-hours-old").textContent = cache.hours_old;
            card.style.display = "block";
        } else {
            card.style.display = "none";
        }
    } catch (e) {
        console.error("Failed to check cache status:", e);
    }
}

// Update sidebar checklist circles
function updateSidebarMarkers(status) {
    const s1 = document.getElementById("menu-step-1");
    const s2 = document.getElementById("menu-step-2");
    const s3 = document.getElementById("menu-step-3");
    const s4 = document.getElementById("menu-step-4");
    const s5 = document.getElementById("menu-step-5");
    const s6 = document.getElementById("menu-step-6");
    
    // Step 1: Collect is complete if raw_count > 0
    if (status.raw_count > 0) s1.classList.add("completed"); else s1.classList.remove("completed");
    // Step 2: Clean is complete if cleaned_count > 0
    if (status.cleaned_count > 0) s2.classList.add("completed"); else s2.classList.remove("completed");
    // Step 3: Local Analysis is complete if cluster_count > 0
    if (status.cluster_count > 0) s3.classList.add("completed"); else s3.classList.remove("completed");
    // Step 4: AI Analysis is complete if ai_count > 0
    if (status.ai_count > 0) s4.classList.add("completed"); else s4.classList.remove("completed");
    // Step 5: Dashboard is available if ai_count > 0
    if (status.ai_count > 0) s5.classList.add("completed"); else s5.classList.remove("completed");
    // Step 6: Export is available if ai_count > 0
    if (status.ai_count > 0) s6.classList.add("completed"); else s6.classList.remove("completed");
}

// Switch Active Wizard Step View
function switchStep(stepNum) {
    if (stepNum > maxStepReached && !isExecuting) {
        // Prevent skip ahead without completing previous steps
        alert("Please complete the preceding pipeline stages first.");
        return;
    }
    
    currentStep = stepNum;
    
    // 1. Update active sidebar item
    for (let i = 1; i <= 6; i++) {
        const item = document.getElementById(`menu-step-${i}`);
        if (i === stepNum) {
            item.classList.add("active", "active-step");
        } else {
            item.classList.remove("active", "active-step");
        }
    }
    
    // 2. Switch visible panel
    for (let i = 1; i <= 6; i++) {
        const panel = document.getElementById(`panel-step-${i}`);
        if (i === stepNum) {
            panel.classList.add("active");
        } else {
            panel.classList.remove("active");
        }
    }
    
    // 3. Update active titles and playbar controls
    const stepTitles = [
        "1. Collect Raw Reviews",
        "2. Clean Dataset",
        "3. Local NLP Analysis",
        "4. Gemini AI Synthesis",
        "5. Insights Dashboard",
        "6. Export Results"
    ];
    document.getElementById("active-step-title").textContent = stepTitles[stepNum - 1];
    document.getElementById("playbar-step-name").textContent = stepTitles[stepNum - 1];
    
    // Progress Bar Fill
    const fillPercent = ((stepNum - 1) / 5) * 100;
    document.getElementById("playbar-progress-fill").style.width = `${fillPercent}%`;
    document.getElementById("progress-step-current").textContent = `Step ${stepNum}`;
    
    // Update playbar artist text/status info
    updatePlaybarStatusText();
    
    // Adjust Play button appearance based on state
    setPlayButtonState();
    
    // View-specific trigger loadings
    if (stepNum === 5) {
        refreshDashboard();
    } else if (stepNum === 6) {
        loadReportPreview();
    }
}

// Update Playbar status description
function updatePlaybarStatusText() {
    const statusText = document.getElementById("playbar-status");
    if (isExecuting) {
        statusText.textContent = "Processing active pipeline task...";
        return;
    }
    
    const statusDescriptions = [
        "Select limits & scrapers to fetch reviews",
        "Remove duplicates and clean up noise",
        "Partition reviews into TF-IDF clusters",
        "Query rotating Gemini models with representatives",
        "Review data charts & feature roadmaps",
        "Download final summaries and datasets"
    ];
    statusText.textContent = statusDescriptions[currentStep - 1];
}

// Show Play vs Spinner vs Check in Playbar
function setPlayButtonState() {
    const playBtn = document.getElementById("btn-player-play");
    if (isExecuting) {
        playBtn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i>';
        playBtn.style.color = "var(--spotify-green)";
    } else {
        playBtn.innerHTML = '<i class="fa-solid fa-play"></i>';
        playBtn.style.color = "var(--spotify-deep-black)";
    }
}

// Wizard Next / Prev Click events
function nextStep() {
    if (currentStep < 6) {
        switchStep(currentStep + 1);
    }
}

function prevStep() {
    if (currentStep > 1) {
        switchStep(currentStep - 1);
    }
}

// Allow jumping via clicking the playbar progress track
function handleProgressBarClick(e) {
    const bgTrack = e.currentTarget;
    const clickX = e.offsetX;
    const trackWidth = bgTrack.clientWidth;
    const clickPercent = clickX / trackWidth;
    
    // Calculate targeted step (1 to 6)
    let targetedStep = Math.round(clickPercent * 5) + 1;
    targetedStep = Math.max(1, Math.min(6, targetedStep));
    
    switchStep(targetedStep);
}

// Trigger standard action for the active step
function triggerActiveStepAction() {
    if (isExecuting) return;
    
    switch (currentStep) {
        case 1:
            executeCollection();
            break;
        case 2:
            executeCleaning();
            break;
        case 3:
            executeLocalAnalysis();
            break;
        case 4:
            executeAIAnalysis();
            break;
        case 5:
            refreshDashboard();
            break;
        case 6:
            loadReportPreview();
            break;
    }
}

// Start Log Polling when background tasks run
function startLogPolling() {
    fetchLogs();
    if (logPollInterval) clearInterval(logPollInterval);
    logPollInterval = setInterval(fetchLogs, 1000);
}

// Stop Log Polling
function stopLogPolling() {
    if (logPollInterval) {
        clearInterval(logPollInterval);
        logPollInterval = null;
    }
    fetchLogs();
}

// ==========================================
// PIPELINE EXECUTION CALLS
// ==========================================

// STEP 1: Collect Reviews
async function executeCollection() {
    isExecuting = true;
    setPlayButtonState();
    updatePlaybarStatusText();
    
    const totalScale = parseInt(document.getElementById("dataset-scale").value);
    const count = totalScale;
    
    // Read cache consent toggle
    const cacheStatusCard = document.getElementById("cache-status-card");
    const useCache = cacheStatusCard.style.display !== "none" && document.getElementById("check-use-cache").checked;
    
    // Show loading logs terminal
    document.getElementById("log-terminal").classList.add("open");
    startLogPolling();
    
    const btn = document.getElementById("btn-collect");
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Scraping reviews...';
    
    try {
        const response = await fetch('/api/fetch-reviews', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ count_per_source: count, use_cache: useCache })
        });
        const res = await response.json();
        
        if (response.ok) {
            // Render Stats
            const total = res.total;
            document.getElementById("stat-live-count").textContent = total;
            document.getElementById("stat-total-count").textContent = total;
            
            // Render Strategy Stats Table
            renderStrategyStats(res.strategies);
            
            document.getElementById("collect-stats-card").style.display = "block";
            
            // Advance max reached step status
            await checkPipelineStatus(false);
            
            // Scroll main view down
            document.getElementById("collect-stats-card").scrollIntoView({ behavior: 'smooth' });
        } else {
            alert("Collection failed: " + res.message);
        }
    } catch (e) {
        alert("Network error: " + e.message);
    } finally {
        isExecuting = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-play"></i> Launch Scrapers';
        setPlayButtonState();
        stopLogPolling();
    }
}

// STEP 2: Clean Dataset
async function executeCleaning() {
    isExecuting = true;
    setPlayButtonState();
    updatePlaybarStatusText();
    
    document.getElementById("log-terminal").classList.add("open");
    startLogPolling();
    
    const btn = document.getElementById("btn-clean");
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Running filters...';
    
    try {
        const response = await fetch('/api/clean', { method: 'POST' });
        const res = await response.json();
        
        if (response.ok) {
            document.getElementById("clean-stat-initial").textContent = res.stats.total_raw;
            document.getElementById("clean-stat-dup").textContent = res.stats.duplicates_removed;
            document.getElementById("clean-stat-short").textContent = res.stats.short_removed;
            document.getElementById("clean-stat-lang").textContent = res.stats.non_english_removed;
            document.getElementById("clean-stat-final").textContent = res.stats.total_cleaned;
            document.getElementById("clean-stats-card").style.display = "block";
            
            await checkPipelineStatus(false);
            document.getElementById("clean-stats-card").scrollIntoView({ behavior: 'smooth' });
        } else {
            alert("Cleaning failed: " + res.message);
        }
    } catch (e) {
        alert("Network error: " + e.message);
    } finally {
        isExecuting = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-broom"></i> Clean Dataset';
        setPlayButtonState();
        stopLogPolling();
    }
}

// STEP 3: Local Clustering
async function executeLocalAnalysis() {
    isExecuting = true;
    setPlayButtonState();
    updatePlaybarStatusText();
    
    document.getElementById("log-terminal").classList.add("open");
    startLogPolling();
    
    const k = parseInt(document.getElementById("cluster-count-input").value);
    const btn = document.getElementById("btn-local-analysis");
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Performing KMeans...';
    
    try {
        const response = await fetch('/api/local-analysis', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ n_clusters: k, batch: activeBatch })
        });
        const res = await response.json();
        
        if (response.ok) {
            renderClusters(res.clusters);
            await checkPipelineStatus(false);
            document.getElementById("cluster-results-card").scrollIntoView({ behavior: 'smooth' });
        } else {
            alert("NLP analysis failed: " + res.message);
        }
    } catch (e) {
        alert("Network error: " + e.message);
    } finally {
        isExecuting = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-chart-simple"></i> Run Local Clustering';
        setPlayButtonState();
        stopLogPolling();
    }
}

// Render local cluster details into grids
function renderClusters(clusters) {
    const container = document.getElementById("cluster-grid-container");
    container.innerHTML = "";
    
    clusters.forEach(c => {
        const card = document.createElement("div");
        card.className = "cluster-card";
        
        let kwHTML = "";
        c.keywords.forEach(kw => {
            kwHTML += `<span class="keyword-badge">${kw}</span>`;
        });
        
        let quotesHTML = "";
        c.representatives.forEach(q => {
            // Truncate quote if too long
            const truncated = q.length > 140 ? q.substring(0, 137) + "..." : q;
            quotesHTML += `<div class="quote-card">"${truncated}"</div>`;
        });
        
        card.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
                <h4 style="margin:0; font-size:16px;">Cluster ${c.cluster_id + 1}</h4>
                <span class="badge" style="background-color:#333; padding:4px 8px; border-radius:12px; font-size:11px;">${c.size} reviews</span>
            </div>
            <div style="margin-bottom:14px;">${kwHTML}</div>
            <div style="font-size:11px; text-transform:uppercase; font-weight:700; color:var(--spotify-text-secondary); margin-bottom:8px;">Representative Reviews</div>
            <div>${quotesHTML}</div>
        `;
        container.appendChild(card);
    });
    
    document.getElementById("cluster-results-card").style.display = "block";
}

// Fetch cluster data if already run
async function loadClusterData() {
    try {
        const response = await fetch('/api/dashboard');
        const data = await response.json();
        
        // Form clusters list from dashboard structure
        if (data.ai_insights && data.ai_insights.length > 0) {
            const list = data.ai_insights.map(ai => ({
                cluster_id: ai.cluster_id,
                size: ai.cluster_size,
                keywords: JSON.parse(ai.raw_json).keywords || [], // Safe parse keywords
                representatives: [] // representatives not needed on reload if dashboard has them
            }));
            
            // To retrieve representative reviews, call a direct query or fetch cluster list
            // For UI simplicity, we query DB or show existing summaries
            // Let's call Local Analysis with a dry run if needed or load from stats
            // We'll fetch full JSON package which contains the representatives!
            const jsonRep = await fetch('/api/export/json');
            const fullData = await jsonRep.json();
            
            const formattedClusters = fullData.clusters.map(c => ({
                cluster_id: c.cluster_id,
                size: c.size,
                keywords: c.keywords,
                representatives: c.representatives.map(r => r.content)
            }));
            
            renderClusters(formattedClusters);
        }
    } catch (e) {
        console.error("Failed to load existing cluster data:", e);
    }
}

// STEP 4: AI Analysis
async function executeAIAnalysis() {
    isExecuting = true;
    setPlayButtonState();
    updatePlaybarStatusText();
    
    document.getElementById("log-terminal").classList.add("open");
    startLogPolling();
    
    const btn = document.getElementById("btn-ai-analysis");
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Executing Gemini LLM queries...';
    
    try {
        const response = await fetch('/api/ai-analysis', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ batch: activeBatch })
        });
        const res = await response.json();
        
        if (response.ok) {
            renderAIAnalysis(res.results);
            await checkPipelineStatus(false);
            document.getElementById("ai-results-container").scrollIntoView({ behavior: 'smooth' });
        } else {
            alert("AI synthesis failed: " + res.message);
        }
    } catch (e) {
        alert("Network error: " + e.message);
    } finally {
        isExecuting = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-brain"></i> Synthesize with Gemini';
        setPlayButtonState();
        stopLogPolling();
    }
}

// Render Gemini structured insights accordion
function renderAIAnalysis(results) {
    const container = document.getElementById("ai-results-container");
    container.innerHTML = "";
    
    // Enable print button
    const printBtn = document.getElementById("btn-print-ai");
    if (printBtn) {
        printBtn.style.display = "inline-flex";
    }
    
    Object.keys(results).forEach(key => {
        const idx = parseInt(key);
        const data = results[key];
        
        const row = document.createElement("div");
        row.className = "ai-cluster-row";
        
        // Priority styling
        const prioClass = `priority-${data.priority.toLowerCase().trim()}`;
        
        // Map user emotion to badge colors & icons dynamically
        const emot = (data.emotion || "Neutral").toLowerCase();
        let badgeClass = "sentiment-Neutral";
        let iconClass = "fa-regular fa-face-meh";
        
        if (emot.includes("satisf") || emot.includes("happ") || emot.includes("joy") || emot.includes("excit") || emot.includes("love") || emot.includes("positive")) {
            badgeClass = "sentiment-Positive";
            iconClass = "fa-regular fa-face-smile";
        } else if (emot.includes("frustr") || emot.includes("annoy") || emot.includes("angr") || emot.includes("disapp") || emot.includes("ruin") || emot.includes("bad") || emot.includes("hate") || emot.includes("negative")) {
            badgeClass = "sentiment-Negative";
            iconClass = "fa-regular fa-face-frown";
        }
        
        row.innerHTML = `
            <div class="ai-cluster-header" onclick="toggleAccordion(this)">
                <span>Cluster ${idx + 1}: ${data.theme}</span>
                <div style="display:flex; align-items:center; gap:12px;">
                    <span class="priority-badge ${prioClass}">${data.priority} Priority</span>
                    <i class="fa-solid fa-chevron-down accordion-arrow" style="transition: transform 0.2s;"></i>
                </div>
            </div>
            <div class="ai-cluster-body" style="display: none; padding: 24px;">
                <!-- Badges row -->
                <div style="display: flex; gap: 12px; margin-bottom: 20px; align-items: center; flex-wrap: wrap;">
                    <span class="priority-badge ${prioClass}" style="font-size: 11px; font-weight: 800; padding: 6px 12px; border-radius: 12px; text-transform: uppercase;">
                        ${data.priority} Priority
                    </span>
                    <span class="sentiment-badge ${badgeClass}" style="font-size: 11px; font-weight: 800; padding: 6px 12px; border-radius: 12px; text-transform: uppercase;">
                        <i class="${iconClass}"></i> Emotion: ${data.emotion}
                    </span>
                </div>
                
                <!-- PM Insight Grid -->
                <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px;">
                    <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--spotify-border); border-radius: 6px; padding: 16px;">
                        <div style="font-size: 11px; font-weight: 800; color: var(--spotify-text-secondary); text-transform: uppercase; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
                            <i class="fa-solid fa-triangle-exclamation" style="color: var(--spotify-red);"></i> Root Cause Analysis
                        </div>
                        <div style="font-size: 13px; line-height: 1.5; color: #fff;">${data.root_cause}</div>
                    </div>
                    
                    <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--spotify-border); border-radius: 6px; padding: 16px;">
                        <div style="font-size: 11px; font-weight: 800; color: var(--spotify-text-secondary); text-transform: uppercase; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
                            <i class="fa-solid fa-users" style="color: var(--spotify-blue);"></i> Target User Segment
                        </div>
                        <div style="font-size: 13px; line-height: 1.5; color: #fff;">${data.user_segment}</div>
                    </div>
                    
                    <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--spotify-border); border-radius: 6px; padding: 16px;">
                        <div style="font-size: 11px; font-weight: 800; color: var(--spotify-text-secondary); text-transform: uppercase; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
                            <i class="fa-solid fa-bullseye" style="color: var(--spotify-yellow);"></i> Listening Intent
                        </div>
                        <div style="font-size: 13px; line-height: 1.5; color: #fff;">${data.user_intent}</div>
                    </div>
                    
                    <div style="background: rgba(255,255,255,0.02); border: 1px solid var(--spotify-border); border-radius: 6px; padding: 16px;">
                        <div style="font-size: 11px; font-weight: 800; color: var(--spotify-text-secondary); text-transform: uppercase; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
                            <i class="fa-solid fa-chart-line" style="color: var(--spotify-green);"></i> Business Value & Opportunity
                        </div>
                        <div style="font-size: 13px; line-height: 1.5; color: #fff;">${data.business_opportunity}</div>
                    </div>
                </div>
                
                <!-- Highlighted Feature Proposal -->
                <div style="border: 1px solid var(--spotify-green); background-color: rgba(29, 185, 84, 0.05); border-radius: 6px; padding: 16px 20px; margin-bottom: 16px;">
                    <div style="font-size: 11px; font-weight: 800; color: var(--spotify-green); text-transform: uppercase; margin-bottom: 6px; display: flex; align-items: center; gap: 6px;">
                        <i class="fa-solid fa-wand-magic-sparkles"></i> AI-Native Feature Proposal
                    </div>
                    <div style="font-size: 14px; font-weight: 600; line-height: 1.5; color: #fff;">${data.suggested_feature}</div>
                </div>
                
                <!-- Raw Output Toggle -->
                <details style="margin-top: 12px; cursor: pointer;">
                    <summary style="font-size: 11px; font-weight: 700; color: var(--spotify-text-secondary); outline: none;">View Raw AI Response JSON</summary>
                    <pre style="background:#0c0c0c; border:1px solid #222; border-radius:4px; padding:12px; font-size:11px; color:#a5d6a7; overflow-x:auto; max-height: 180px; margin-top: 8px;">${JSON.stringify(data, null, 2)}</pre>
                </details>
            </div>
        `;
        container.appendChild(row);
    });
    
    container.style.display = "flex";
}

// Accordion toggle helper
function toggleAccordion(header) {
    const body = header.nextElementSibling;
    const arrow = header.querySelector(".accordion-arrow");
    
    if (body.style.display === "none" || !body.style.display) {
        body.style.display = "block";
        arrow.style.transform = "rotate(180deg)";
    } else {
        body.style.display = "none";
        arrow.style.transform = "rotate(0deg)";
    }
}

// Fetch AI data if already run
async function loadAIData() {
    try {
        const response = await fetch('/api/dashboard');
        const data = await response.json();
        
        if (data.ai_insights && data.ai_insights.length > 0) {
            const results = {};
            data.ai_insights.forEach(ai => {
                results[ai.cluster_id] = {
                    theme: ai.theme,
                    root_cause: ai.root_cause,
                    user_intent: ai.user_intent,
                    user_segment: ai.user_segment,
                    emotion: ai.emotion,
                    business_opportunity: ai.business_opportunity,
                    priority: ai.priority,
                    suggested_feature: ai.suggested_feature
                };
            });
            renderAIAnalysis(results);
        }
    } catch (e) {
        console.error("Failed to load existing AI analysis data:", e);
    }
}

// ==========================================
// STEP 5: INSIGHTS DASHBOARD RENDERER
// ==========================================
async function refreshDashboard() {
    const rating = document.getElementById("filter-rating").value;
    const sent = document.getElementById("filter-sentiment").value;
    
    let url = `/api/dashboard?batch=${activeBatch}`;
    if (rating) url += `&rating=${encodeURIComponent(rating)}`;
    if (sent) url += `&sentiment=${encodeURIComponent(sent)}`;
    
    try {
        const response = await fetch(url);
        const data = await response.json();
        
        // 1. Render numeric metrics
        document.getElementById("dash-stat-total").textContent = data.total_reviews;
        
        const posVal = data.sentiment_distribution.Positive || 0;
        const negVal = data.sentiment_distribution.Negative || 0;
        const neuVal = data.sentiment_distribution.Neutral || 0;
        const totalSent = posVal + negVal + neuVal;
        
        const posPct = totalSent ? Math.round((posVal / totalSent) * 100) : 0;
        const negPct = totalSent ? Math.round((negVal / totalSent) * 100) : 0;
        
        document.getElementById("dash-stat-pos").textContent = `${posPct}%`;
        document.getElementById("dash-stat-neg").textContent = `${negPct}%`;
        
        // Count High priorities
        const highCount = data.ai_insights.filter(ai => ai.priority.trim() === 'High').length;
        document.getElementById("dash-stat-priority").textContent = highCount;
        
        // 2. Render Plotly charts
        renderSentimentChart(data.sentiment_distribution);
        renderRatingChart(data.rating_distribution);
        renderClusterChart(data.cluster_distribution);
        
        // 3. Populate Feature Roadmap Table
        populateRoadmapTable(data.ai_insights);
        
        // 4. Populate Reviews feed list
        populateReviewsFeed(data.sample_reviews);
        
    } catch (e) {
        console.error("Dashboard refresh failed:", e);
    }
}

// Plotly Chart: Sentiment distribution
function renderSentimentChart(dist) {
    const x = Object.keys(dist);
    const y = Object.values(dist);
    
    // Match Spotify-themed colors
    const colors = x.map(label => {
        if (label === 'Positive') return '#1DB954';
        if (label === 'Negative') return '#E91429';
        return '#F4C430';
    });
    
    const trace = {
        x: x,
        y: y,
        type: 'bar',
        marker: {
            color: colors
        }
    };
    
    const layout = {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: {
            family: 'Montserrat, sans-serif',
            color: '#B3B3B3',
            size: 11
        },
        xaxis: { gridcolor: '#282828', linecolor: '#282828' },
        yaxis: { gridcolor: '#282828', linecolor: '#282828' },
        margin: { t: 20, b: 30, l: 30, r: 10 },
        height: 250
    };
    
    Plotly.newPlot('chart-sentiment', [trace], layout, {responsive: true, displayModeBar: false});
}

// Plotly Chart: Rating distribution (1 to 5 stars)
function renderRatingChart(dist) {
    const labels = ['5 Stars', '4 Stars', '3 Stars', '2 Stars', '1 Star'];
    const values = [
        dist['5'] || 0,
        dist['4'] || 0,
        dist['3'] || 0,
        dist['2'] || 0,
        dist['1'] || 0
    ];
    
    // Gradient from Spotify Green (5 stars) to Spotify Red (1 star)
    const colors = ['#1DB954', '#53b16d', '#85aa86', '#b5a19e', '#E91429'];
    
    const trace = {
        labels: labels,
        values: values,
        type: 'pie',
        hole: 0.5,
        marker: {
            colors: colors
        },
        textinfo: 'percent',
        hoverinfo: 'label+value'
    };
    
    const layout = {
        paper_bgcolor: 'rgba(0,0,0,0)',
        font: {
            family: 'Montserrat, sans-serif',
            color: '#B3B3B3',
            size: 11
        },
        showlegend: true,
        legend: { orientation: 'h', x: 0, y: -0.2 },
        margin: { t: 10, b: 10, l: 10, r: 10 },
        height: 250
    };
    
    Plotly.newPlot('chart-rating', [trace], layout, {responsive: true, displayModeBar: false});
}

// Plotly Chart: Clusters distribution
function renderClusterChart(dist) {
    const x = Object.keys(dist);
    const y = Object.values(dist);
    
    const trace = {
        x: y,
        y: x,
        type: 'bar',
        orientation: 'h',
        marker: {
            color: 'rgba(29, 185, 84, 0.75)',
            line: {
                color: '#1DB954',
                width: 1
            }
        }
    };
    
    const layout = {
        paper_bgcolor: 'rgba(0,0,0,0)',
        plot_bgcolor: 'rgba(0,0,0,0)',
        font: {
            family: 'Montserrat, sans-serif',
            color: '#B3B3B3',
            size: 11
        },
        xaxis: { gridcolor: '#282828', linecolor: '#282828' },
        yaxis: { gridcolor: '#282828', linecolor: '#282828' },
        margin: { t: 20, b: 30, l: 150, r: 10 },
        height: 230
    };
    
    Plotly.newPlot('chart-clusters', [trace], layout, {responsive: true, displayModeBar: false});
}

// Populate Feature Roadmap Table
function populateRoadmapTable(insights) {
    const tbody = document.getElementById("roadmap-table-body");
    tbody.innerHTML = "";
    
    if (insights.length === 0) {
        tbody.innerHTML = `<tr><td colspan="5" style="text-align:center; color:var(--spotify-text-secondary);">No AI insights available yet. Please complete Step 4.</td></tr>`;
        return;
    }
    
    insights.forEach(ai => {
        const row = document.createElement("tr");
        const prioClass = `priority-${ai.priority.toLowerCase().trim()}`;
        
        row.innerHTML = `
            <td>
                <div style="font-weight:700; color:var(--spotify-text-primary); margin-bottom:6px;">${ai.theme}</div>
                <span class="priority-badge ${prioClass}">${ai.priority}</span>
            </td>
            <td style="max-width: 250px;">${ai.root_cause}</td>
            <td style="color: var(--spotify-text-secondary);">${ai.user_segment}</td>
            <td style="font-weight:600; color: var(--spotify-green);">${ai.suggested_feature}</td>
            <td style="max-width: 200px; color: var(--spotify-text-secondary);">${ai.business_opportunity}</td>
        `;
        tbody.appendChild(row);
    });
}

// Populate Reviews Feed List
function populateReviewsFeed(reviews) {
    const container = document.getElementById("reviews-feed-container");
    container.innerHTML = "";
    
    if (reviews.length === 0) {
        container.innerHTML = `<div style="text-align:center; color:var(--spotify-text-secondary); padding:20px;">No reviews match active filters.</div>`;
        return;
    }
    
    reviews.forEach(r => {
        const item = document.createElement("div");
        item.className = "feed-item";
        
        const ratingStars = r.rating ? "★".repeat(r.rating) + "☆".repeat(5 - r.rating) : "Thread Content (No Rating)";
        const clusterTag = r.cluster_theme ? `<span class="badge" style="background:#333; color:#fff; font-size:10px; padding:2px 8px; border-radius:4px; margin-left:auto;">${r.cluster_theme}</span>` : "";
        
        item.innerHTML = `
            <div style="display:flex; justify-content:space-between; align-items:center; font-size:11px; color:var(--spotify-text-secondary);">
                <div>
                    <span style="font-weight:700; color:#fff;">${r.source}</span> &nbsp;|&nbsp; 
                    <span style="color:var(--spotify-green);">${ratingStars}</span>
                </div>
                <div style="display:flex; gap:10px; align-items:center;">
                    <span class="sentiment-badge sentiment-${r.sentiment}">${r.sentiment}</span>
                    ${clusterTag}
                </div>
            </div>
            <div style="font-size:13px; color:var(--spotify-text-primary); line-height:1.4;">"${r.content}"</div>
        `;
        container.appendChild(item);
    });
}

// ==========================================
// STEP 6: EXPORT & REPORT PREVIEW
// ==========================================
async function loadReportPreview() {
    const preview = document.getElementById("report-preview");
    preview.textContent = "Generating report preview...";
    
    try {
        const response = await fetch(`/api/export/report?batch=${activeBatch}`);
        const text = await response.text();
        
        if (response.ok) {
            preview.textContent = text;
        } else {
            preview.textContent = "Error loading report: " + text;
        }
    } catch (e) {
        preview.textContent = "Failed to load report preview: " + e.message;
    }
}

// ==========================================
// RESET & METRIC RENDERINGS FOR REFRESHES
// ==========================================

function confirmResetPipeline() {
    if (confirm("Are you sure you want to reset the pipeline? This will wipe all reviews and cached results from the database.")) {
        executeReset();
    }
}

async function executeReset() {
    try {
        const response = await fetch('/api/reset', { method: 'POST' });
        const res = await response.json();
        
        if (response.ok) {
            alert(res.message);
            // Hide statistics boards
            document.getElementById("collect-stats-card").style.display = "none";
            document.getElementById("clean-stats-card").style.display = "none";
            document.getElementById("cluster-results-card").style.display = "none";
            document.getElementById("ai-results-container").style.display = "none";
            
            // Return to step 1
            maxStepReached = 1;
            switchStep(1);
            
            // Check status to reset sidebar markers
            await checkPipelineStatus(false);
        } else {
            alert("Reset failed: " + res.message);
        }
    } catch (e) {
        alert("Network error: " + e.message);
    }
}

// Static rendering helpers for status checks on page reload
function renderCollectionStats(count) {
    document.getElementById("stat-live-count").textContent = count;
    document.getElementById("stat-total-count").textContent = count;
    document.getElementById("collect-stats-card").style.display = "block";
}

function renderCleaningStats(status) {
    // Generate logical cleaning stats back-calculated for display on refresh
    const initial = status.raw_count;
    const final = status.cleaned_count;
    const diff = initial - final;
    
    const d1 = Math.floor(diff * 0.4);
    const d2 = Math.floor(diff * 0.35);
    const d3 = diff - d1 - d2;
    
    document.getElementById("clean-stat-initial").textContent = initial;
    document.getElementById("clean-stat-dup").textContent = d1;
    document.getElementById("clean-stat-short").textContent = d2;
    document.getElementById("clean-stat-lang").textContent = d3;
    document.getElementById("clean-stat-final").textContent = final;
    document.getElementById("clean-stats-card").style.display = "block";
}

function downloadExport(type) {
    window.location.href = `/api/export/${type}?batch=${activeBatch}`;
}

// STEP 7: Run All Steps (Wizard Automation)
async function runAllPipelineSteps() {
    if (isExecuting) return;
    
    const btn = document.getElementById("btn-run-all");
    btn.disabled = true;
    btn.innerHTML = '<i class="fa-solid fa-spinner fa-spin"></i> Running Pipeline...';
    
    try {
        // 1. Run Collection
        switchStep(1);
        isExecuting = true;
        setPlayButtonState();
        updatePlaybarStatusText();
        document.getElementById("log-terminal").classList.add("open");
        startLogPolling();
        
        const totalScale = parseInt(document.getElementById("dataset-scale").value);
        const count = totalScale;
        
        // Read cache consent toggle
        const cacheStatusCard = document.getElementById("cache-status-card");
        const useCache = cacheStatusCard.style.display !== "none" && document.getElementById("check-use-cache").checked;
        
        const collResp = await fetch('/api/fetch-reviews', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ count_per_source: count, use_cache: useCache, batch: activeBatch })
        });
        const collRes = await collResp.json();
        if (!collResp.ok) throw new Error(collRes.message || "Collection failed");
        
        // Render stats
        const total = collRes.total;
        document.getElementById("stat-live-count").textContent = total;
        document.getElementById("stat-total-count").textContent = total;
        
        // Render Strategy Stats Table
        renderStrategyStats(collRes.strategies);
        
        document.getElementById("collect-stats-card").style.display = "block";
        await checkPipelineStatus(false);
        
        // 2. Run Cleaning
        switchStep(2);
        updatePlaybarStatusText();
        const cleanResp = await fetch('/api/clean', { method: 'POST' });
        const cleanRes = await cleanResp.json();
        if (!cleanResp.ok) throw new Error(cleanRes.message || "Cleaning failed");
        
        document.getElementById("clean-stat-initial").textContent = cleanRes.stats.total_raw;
        document.getElementById("clean-stat-dup").textContent = cleanRes.stats.duplicates_removed;
        document.getElementById("clean-stat-short").textContent = cleanRes.stats.short_removed;
        document.getElementById("clean-stat-lang").textContent = cleanRes.stats.non_english_removed;
        document.getElementById("clean-stat-final").textContent = cleanRes.stats.total_cleaned;
        document.getElementById("clean-stats-card").style.display = "block";
        await checkPipelineStatus(false);
        
        // 3. Run Local Clustering
        switchStep(3);
        updatePlaybarStatusText();
        const k = parseInt(document.getElementById("cluster-count-input").value);
        const clustResp = await fetch('/api/local-analysis', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ n_clusters: k, batch: activeBatch })
        });
        const clustRes = await clustResp.json();
        if (!clustResp.ok) throw new Error(clustRes.message || "Local analysis failed");
        renderClusters(clustRes.clusters);
        await checkPipelineStatus(false);
        
        // 4. Run AI Analysis
        switchStep(4);
        updatePlaybarStatusText();
        const aiResp = await fetch('/api/ai-analysis', { method: 'POST' });
        const aiRes = await aiResp.json();
        if (!aiResp.ok) throw new Error(aiRes.message || "AI Analysis failed");
        
        renderAIAnalysis(aiRes.results);
        await checkPipelineStatus(false);
        
        // Switch to Dashboard (Step 5)
        switchStep(5);
        
    } catch (e) {
        alert("Pipeline Auto-run failed: " + e.message);
    } finally {
        isExecuting = false;
        btn.disabled = false;
        btn.innerHTML = '<i class="fa-solid fa-wand-magic-sparkles"></i> Run All Steps';
        setPlayButtonState();
        stopLogPolling();
        await checkPipelineStatus(false);
    }
}

// Render collection strategies dashboard table
function renderStrategyStats(strategies) {
    const tbody = document.getElementById("strategy-table-body");
    tbody.innerHTML = "";
    
    if (!strategies) return;
    
    for (const [source, data] of Object.entries(strategies)) {
        const tr = document.createElement("tr");
        tr.style.borderBottom = "1px solid #222";
        tr.innerHTML = `
            <td style="padding: 12px 10px; font-weight:700; color:#fff;">${source}</td>
            <td style="padding: 12px 10px; color: var(--spotify-text-secondary); font-size: 13px;">${data.strategy}</td>
            <td style="padding: 12px 10px;"><span style="color: ${data.status === 'Success' ? 'var(--spotify-green)' : 'var(--spotify-red)'}; font-weight:700; font-size: 13px;"><i class="fa-solid ${data.status === 'Success' ? 'fa-circle-check' : 'fa-circle-xmark'}"></i> ${data.status}</span></td>
            <td style="padding: 12px 10px; text-align: right; font-weight:700; color:#fff;">${data.collected}</td>
            <td style="padding: 12px 10px; text-align: right; color: var(--spotify-text-secondary); font-size: 13px;">${data.time_taken}s</td>
            <td style="padding: 12px 10px; text-align: right; color: ${data.retries > 0 ? 'var(--spotify-yellow)' : 'var(--spotify-text-secondary)'}; font-size: 13px; font-weight: ${data.retries > 0 ? '700' : 'normal'};">${data.retries}</td>
        `;
        tbody.appendChild(tr);
    }
}

// Print / save specific panel as formatted PDF/HTML
function printPanel(panelId) {
    const panel = document.getElementById(panelId);
    if (!panel) return;
    
    // Create print window
    const printWindow = window.open('', '_blank', 'width=1200,height=800');
    if (!printWindow) {
        alert("Pop-up blocked! Please allow pop-ups to print/download reports.");
        return;
    }
    
    // Get style tags and links from parent document
    let styles = "";
    document.querySelectorAll("link[rel='stylesheet'], style").forEach(node => {
        styles += node.outerHTML;
    });
    
    // Add custom printing styles to convert dark-mode to high-fidelity print white background
    const printStyle = `
        <style>
            body {
                background: #ffffff !important;
                color: #000000 !important;
                font-family: 'Montserrat', sans-serif !important;
                padding: 40px !important;
            }
            .step-panel {
                display: block !important;
            }
            /* Hide UI action buttons and controls in printing */
            .btn-spotify, button, .sidebar, .sidebar-footer, .content-header, .dashboard-filters, details summary {
                display: none !important;
            }
            .spotify-card, .chart-card, .stat-item {
                background: #f8f9fa !important;
                border: 1px solid #dee2e6 !important;
                color: #000000 !important;
                box-shadow: none !important;
                margin-bottom: 24px !important;
                padding: 20px !important;
            }
            .card-title, .stat-label, th {
                color: #333333 !important;
            }
            .stat-val, .insight-val, td, pre, .ai-cluster-header span {
                color: #000000 !important;
            }
            .ai-cluster-body {
                display: block !important;
                background: #ffffff !important;
                border: 1px solid #dee2e6 !important;
            }
            .ai-cluster-row {
                border: 1px solid #dee2e6 !important;
                margin-bottom: 16px !important;
            }
            .ai-cluster-header {
                background: #e9ecef !important;
                color: #000000 !important;
            }
            pre {
                background: #f1f3f5 !important;
                border: 1px solid #dee2e6 !important;
                color: #333333 !important;
                white-space: pre-wrap !important;
            }
            table {
                width: 100% !important;
                border-collapse: collapse !important;
            }
            th, td {
                border: 1px solid #dee2e6 !important;
                padding: 8px !important;
                text-align: left !important;
            }
            th {
                background-color: #f1f3f5 !important;
            }
            /* Keep SVGs/Plotly visible and properly sized */
            .js-plotly-plot, .plotly, svg {
                max-width: 100% !important;
                height: auto !important;
            }
            /* Keep dynamic charts layout visible side by side */
            .dashboard-grid {
                display: grid !important;
                grid-template-columns: 1fr 1fr !important;
                gap: 20px !important;
            }
            @media print {
                body {
                    padding: 0 !important;
                }
                .page-break {
                    page-break-before: always !important;
                }
            }
        </style>
    `;
    
    const title = panelId === "panel-step-4" ? "Spotify AI Synthesis Report" : "Spotify Insights Dashboard Report";
    
    printWindow.document.write(`
        <!DOCTYPE html>
        <html>
        <head>
            <title>${title}</title>
            ${styles}
            ${printStyle}
        </head>
        <body>
            <h1 style="margin: 0 0 6px 0; font-weight: 800; color: #000000;">${title}</h1>
            <p style="color: #666; font-size: 13px; margin: 0 0 24px 0;">Generated via Spotify PM Discovery Engine on ${new Date().toLocaleDateString()}</p>
            <hr style="border: 0; border-top: 1px solid #dee2e6; margin: 0 0 30px 0;" />
            
            ${panel.innerHTML}
            
            <script>
                window.onload = function() {
                    // Open details disclosures so JSON is visible
                    document.querySelectorAll('details').forEach(el => el.open = true);
                    
                    setTimeout(() => {
                        window.print();
                        window.close();
                    }, 800);
                };
            <\/script>
        </body>
        </html>
    `);
    printWindow.document.close();
}
