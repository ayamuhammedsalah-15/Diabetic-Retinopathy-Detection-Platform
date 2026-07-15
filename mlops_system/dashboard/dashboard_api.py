"""
Monitoring Dashboards API
FastAPI service providing REST endpoints for MLOps monitoring dashboards
"""

from fastapi import FastAPI, HTTPException, Query, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional
import json
import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Import MLOps services
from .model_registry import ModelRegistryService
from .prediction_logger import PredictionLogger
from .model_monitor import ModelMonitor
from .experiment_tracker import ExperimentTracker
from .retraining_pipeline import RetrainingPipeline
from .alert_manager import AlertManager

logger = logging.getLogger(__name__)

app = FastAPI(
    title="MLOps Monitoring Dashboard API",
    description="API for MLOps monitoring and visualization",
    version="1.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models
class ModelOverviewResponse(BaseModel):
    model_name: str
    current_version: str
    status: str
    health_score: float
    total_predictions: int
    avg_confidence: float
    avg_latency_ms: int
    error_rate: float
    last_updated: datetime

class PredictionMetricsResponse(BaseModel):
    model_version: str
    time_window_hours: int
    total_predictions: int
    successful_predictions: int
    success_rate: float
    average_confidence: float
    average_latency_ms: int
    prediction_distribution: Dict[str, int]

class DriftDetectionResponse(BaseModel):
    model_registry_id: int
    drift_detected: bool
    drift_score: float
    drift_type: str
    feature_name: Optional[str]
    detection_timestamp: datetime
    baseline_distribution: Dict[str, Any]
    current_distribution: Dict[str, Any]

class ExperimentSummaryResponse(BaseModel):
    experiment_id: str
    experiment_name: str
    project_name: str
    status: str
    start_time: datetime
    end_time: Optional[datetime]
    total_runs: int
    best_run_id: Optional[str]
    best_metric_value: Optional[float]

class AlertSummaryResponse(BaseModel):
    alert_id: str
    rule_name: str
    severity: str
    message: str
    triggered_at: datetime
    status: str
    metric_name: Optional[str]
    metric_value: Optional[float]

class RetrainingJobResponse(BaseModel):
    job_id: str
    trigger_type: str
    trigger_reason: str
    job_status: str
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    deployment_decision: Optional[str]
    deployment_reason: Optional[str]

# Global services (initialized in startup)
model_registry = None
prediction_logger = None
model_monitor = None
experiment_tracker = None
retraining_pipeline = None
alert_manager = None

@app.on_event("startup")
async def startup_event():
    """Initialize MLOps services"""
    global model_registry, prediction_logger, model_monitor, experiment_tracker
    global retraining_pipeline, alert_manager
    
    # Database URL - should be configured via environment variables
    database_url = "postgresql://postgres:postgres123@localhost:5432/EyeDiseaseDB"
    redis_url = "redis://localhost:6379"
    
    # Initialize services
    model_registry = ModelRegistryService(database_url, "/tmp/mlops/models")
    prediction_logger = PredictionLogger(database_url, redis_url)
    model_monitor = ModelMonitor(database_url)
    experiment_tracker = ExperimentTracker(database_url, "/tmp/mlops/artifacts")
    retraining_pipeline = RetrainingPipeline(database_url, model_registry, experiment_tracker)
    alert_manager = AlertManager(database_url)
    
    # Start background services
    await prediction_logger.start_background_processing()
    
    logger.info("MLOps Dashboard API started successfully")

@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup resources"""
    if prediction_logger:
        await prediction_logger.stop_background_processing()
    logger.info("MLOps Dashboard API shutdown")

# Dashboard HTML
@app.get("/", response_class=HTMLResponse)
async def dashboard_home():
    """Main dashboard page"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>MLOps Monitoring Dashboard</title>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <script src="https://cdn.jsdelivr.net/npm/axios/dist/axios.min.js"></script>
        <style>
            body { font-family: Arial, sans-serif; margin: 0; padding: 20px; background-color: #f5f5f5; }
            .header { background-color: #2c3e50; color: white; padding: 20px; margin: -20px -20px 20px -20px; }
            .dashboard-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; }
            .card { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .metric-value { font-size: 2em; font-weight: bold; color: #2c3e50; }
            .metric-label { color: #7f8c8d; margin-top: 5px; }
            .status-good { color: #27ae60; }
            .status-warning { color: #f39c12; }
            .status-critical { color: #e74c3c; }
            .chart-container { position: relative; height: 300px; }
            .alert-item { padding: 10px; margin: 5px 0; border-left: 4px solid #3498db; background: #ecf0f1; }
            .alert-high { border-left-color: #e74c3c; }
            .alert-medium { border-left-color: #f39c12; }
            .alert-low { border-left-color: #27ae60; }
            .nav-tabs { display: flex; border-bottom: 1px solid #ddd; margin-bottom: 20px; }
            .nav-tab { padding: 10px 20px; cursor: pointer; border: none; background: none; }
            .nav-tab.active { border-bottom: 2px solid #3498db; }
            .tab-content { display: none; }
            .tab-content.active { display: block; }
        </style>
    </head>
    <body>
        <div class="header">
            <h1>MLOps Monitoring Dashboard</h1>
            <p>Eye Disease Detection Platform - Real-time Model Monitoring</p>
        </div>
        
        <div class="nav-tabs">
            <button class="nav-tab active" onclick="showTab('overview')">Overview</button>
            <button class="nav-tab" onclick="showTab('models')">Models</button>
            <button class="nav-tab" onclick="showTab('predictions')">Predictions</button>
            <button class="nav-tab" onclick="showTab('experiments')">Experiments</button>
            <button class="nav-tab" onclick="showTab('alerts')">Alerts</button>
            <button class="nav-tab" onclick="showTab('retraining')">Retraining</button>
        </div>
        
        <!-- Overview Tab -->
        <div id="overview" class="tab-content active">
            <div class="dashboard-grid">
                <div class="card">
                    <h3>System Health</h3>
                    <div class="metric-value status-good" id="health-score">--</div>
                    <div class="metric-label">Overall Health Score</div>
                </div>
                <div class="card">
                    <h3>Total Predictions (24h)</h3>
                    <div class="metric-value" id="total-predictions">--</div>
                    <div class="metric-label">Last 24 Hours</div>
                </div>
                <div class="card">
                    <h3>Active Models</h3>
                    <div class="metric-value" id="active-models">--</div>
                    <div class="metric-label">In Production</div>
                </div>
                <div class="card">
                    <h3>Active Alerts</h3>
                    <div class="metric-value" id="active-alerts">--</div>
                    <div class="metric-label">Requiring Attention</div>
                </div>
            </div>
            
            <div class="card" style="margin-top: 20px;">
                <h3>Prediction Volume (Last 24 Hours)</h3>
                <div class="chart-container">
                    <canvas id="prediction-volume-chart"></canvas>
                </div>
            </div>
        </div>
        
        <!-- Models Tab -->
        <div id="models" class="tab-content">
            <div class="card">
                <h3>Model Registry</h3>
                <div id="models-list"></div>
            </div>
        </div>
        
        <!-- Predictions Tab -->
        <div id="predictions" class="tab-content">
            <div class="dashboard-grid">
                <div class="card">
                    <h3>Recent Performance</h3>
                    <div class="chart-container">
                        <canvas id="performance-chart"></canvas>
                    </div>
                </div>
                <div class="card">
                    <h3>Confidence Distribution</h3>
                    <div class="chart-container">
                        <canvas id="confidence-chart"></canvas>
                    </div>
                </div>
            </div>
            
            <div class="card" style="margin-top: 20px;">
                <h3>Drift Detection</h3>
                <div id="drift-alerts"></div>
            </div>
        </div>
        
        <!-- Experiments Tab -->
        <div id="experiments" class="tab-content">
            <div class="card">
                <h3>Recent Experiments</h3>
                <div id="experiments-list"></div>
            </div>
        </div>
        
        <!-- Alerts Tab -->
        <div id="alerts" class="tab-content">
            <div class="card">
                <h3>Recent Alerts</h3>
                <div id="alerts-list"></div>
            </div>
        </div>
        
        <!-- Retraining Tab -->
        <div id="retraining" class="tab-content">
            <div class="card">
                <h3>Retraining History</h3>
                <div id="retraining-list"></div>
            </div>
        </div>
        
        <script>
            let charts = {};
            
            function showTab(tabName) {
                // Hide all tabs
                document.querySelectorAll('.tab-content').forEach(tab => {
                    tab.classList.remove('active');
                });
                document.querySelectorAll('.nav-tab').forEach(tab => {
                    tab.classList.remove('active');
                });
                
                // Show selected tab
                document.getElementById(tabName).classList.add('active');
                event.target.classList.add('active');
                
                // Load tab data
                loadTabData(tabName);
            }
            
            function loadTabData(tabName) {
                switch(tabName) {
                    case 'overview':
                        loadOverviewData();
                        break;
                    case 'models':
                        loadModelsData();
                        break;
                    case 'predictions':
                        loadPredictionsData();
                        break;
                    case 'experiments':
                        loadExperimentsData();
                        break;
                    case 'alerts':
                        loadAlertsData();
                        break;
                    case 'retraining':
                        loadRetrainingData();
                        break;
                }
            }
            
            async function loadOverviewData() {
                try {
                    // Load system metrics
                    const response = await axios.get('/api/overview');
                    const data = response.data;
                    
                    document.getElementById('health-score').textContent = data.overall_health_score.toFixed(1);
                    document.getElementById('total-predictions').textContent = data.total_predictions_24h.toLocaleString();
                    document.getElementById('active-models').textContent = data.active_models;
                    document.getElementById('active-alerts').textContent = data.active_alerts;
                    
                    // Update health score color
                    const healthElement = document.getElementById('health-score');
                    healthElement.className = 'metric-value';
                    if (data.overall_health_score >= 90) {
                        healthElement.classList.add('status-good');
                    } else if (data.overall_health_score >= 70) {
                        healthElement.classList.add('status-warning');
                    } else {
                        healthElement.classList.add('status-critical');
                    }
                    
                    // Load prediction volume chart
                    loadPredictionVolumeChart(data.prediction_volume);
                    
                } catch (error) {
                    console.error('Error loading overview data:', error);
                }
            }
            
            async function loadModelsData() {
                try {
                    const response = await axios.get('/api/models');
                    const models = response.data;
                    
                    const modelsList = document.getElementById('models-list');
                    modelsList.innerHTML = models.map(model => `
                        <div class="card" style="margin: 10px 0;">
                            <h4>${model.model_name} v${model.model_version}</h4>
                            <p>Status: <span class="status-${model.status}">${model.status}</span></p>
                            <p>Health Score: ${model.health_score.toFixed(1)}</p>
                            <p>Total Predictions: ${model.total_predictions.toLocaleString()}</p>
                            <p>Avg Confidence: ${(model.avg_confidence * 100).toFixed(1)}%</p>
                            <p>Avg Latency: ${model.avg_latency_ms}ms</p>
                            <p>Error Rate: ${(model.error_rate * 100).toFixed(2)}%</p>
                        </div>
                    `).join('');
                    
                } catch (error) {
                    console.error('Error loading models data:', error);
                }
            }
            
            async function loadPredictionsData() {
                try {
                    const response = await axios.get('/api/predictions/metrics');
                    const metrics = response.data;
                    
                    // Load performance chart
                    loadPerformanceChart(metrics.performance_trend);
                    
                    // Load confidence chart
                    loadConfidenceChart(metrics.confidence_distribution);
                    
                } catch (error) {
                    console.error('Error loading predictions data:', error);
                }
            }
            
            async function loadExperimentsData() {
                try {
                    const response = await axios.get('/api/experiments');
                    const experiments = response.data;
                    
                    const experimentsList = document.getElementById('experiments-list');
                    experimentsList.innerHTML = experiments.map(exp => `
                        <div class="card" style="margin: 10px 0;">
                            <h4>${exp.experiment_name}</h4>
                            <p>Project: ${exp.project_name}</p>
                            <p>Status: <span class="status-${exp.status}">${exp.status}</span></p>
                            <p>Started: ${new Date(exp.start_time).toLocaleString()}</p>
                            <p>Total Runs: ${exp.total_runs}</p>
                            ${exp.best_run_id ? `<p>Best Run: ${exp.best_run_id}</p>` : ''}
                        </div>
                    `).join('');
                    
                } catch (error) {
                    console.error('Error loading experiments data:', error);
                }
            }
            
            async function loadAlertsData() {
                try {
                    const response = await axios.get('/api/alerts/recent');
                    const alerts = response.data;
                    
                    const alertsList = document.getElementById('alerts-list');
                    alertsList.innerHTML = alerts.map(alert => `
                        <div class="alert-item alert-${alert.severity}">
                            <h4>${alert.rule_name}</h4>
                            <p>${alert.message}</p>
                            <p>Severity: ${alert.severity.toUpperCase()}</p>
                            <p>Triggered: ${new Date(alert.triggered_at).toLocaleString()}</p>
                            <p>Status: ${alert.status}</p>
                        </div>
                    `).join('');
                    
                } catch (error) {
                    console.error('Error loading alerts data:', error);
                }
            }
            
            async function loadRetrainingData() {
                try {
                    const response = await axios.get('/api/retraining/history');
                    const jobs = response.data;
                    
                    const retrainingList = document.getElementById('retraining-list');
                    retrainingList.innerHTML = jobs.map(job => `
                        <div class="card" style="margin: 10px 0;">
                            <h4>Job: ${job.job_id.substring(0, 8)}</h4>
                            <p>Trigger: ${job.trigger_type}</p>
                            <p>Reason: ${job.trigger_reason}</p>
                            <p>Status: <span class="status-${job.job_status}">${job.job_status}</span></p>
                            <p>Started: ${job.started_at ? new Date(job.started_at).toLocaleString() : 'Not started'}</p>
                            ${job.completed_at ? `<p>Completed: ${new Date(job.completed_at).toLocaleString()}</p>` : ''}
                            ${job.deployment_decision ? `<p>Deployment: ${job.deployment_decision}</p>` : ''}
                        </div>
                    `).join('');
                    
                } catch (error) {
                    console.error('Error loading retraining data:', error);
                }
            }
            
            function loadPredictionVolumeChart(data) {
                const ctx = document.getElementById('prediction-volume-chart').getContext('2d');
                
                if (charts.predictionVolume) {
                    charts.predictionVolume.destroy();
                }
                
                charts.predictionVolume = new Chart(ctx, {
                    type: 'line',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            label: 'Predictions per Hour',
                            data: data.values,
                            borderColor: '#3498db',
                            backgroundColor: 'rgba(52, 152, 219, 0.1)',
                            fill: true
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: {
                            y: {
                                beginAtZero: true
                            }
                        }
                    }
                });
            }
            
            function loadPerformanceChart(data) {
                const ctx = document.getElementById('performance-chart').getContext('2d');
                
                if (charts.performance) {
                    charts.performance.destroy();
                }
                
                charts.performance = new Chart(ctx, {
                    type: 'line',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            label: 'Accuracy',
                            data: data.accuracy,
                            borderColor: '#27ae60',
                            yAxisID: 'y'
                        }, {
                            label: 'Latency (ms)',
                            data: data.latency,
                            borderColor: '#e74c3c',
                            yAxisID: 'y1'
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: {
                            y: {
                                type: 'linear',
                                display: true,
                                position: 'left',
                                beginAtZero: true,
                                max: 100
                            },
                            y1: {
                                type: 'linear',
                                display: true,
                                position: 'right',
                                beginAtZero: true,
                                grid: {
                                    drawOnChartArea: false
                                }
                            }
                        }
                    }
                });
            }
            
            function loadConfidenceChart(data) {
                const ctx = document.getElementById('confidence-chart').getContext('2d');
                
                if (charts.confidence) {
                    charts.confidence.destroy();
                }
                
                charts.confidence = new Chart(ctx, {
                    type: 'bar',
                    data: {
                        labels: data.labels,
                        datasets: [{
                            label: 'Number of Predictions',
                            data: data.values,
                            backgroundColor: '#3498db'
                        }]
                    },
                    options: {
                        responsive: true,
                        maintainAspectRatio: false,
                        scales: {
                            y: {
                                beginAtZero: true
                            }
                        }
                    }
                });
            }
            
            // Auto-refresh data every 30 seconds
            setInterval(() => {
                const activeTab = document.querySelector('.tab-content.active').id;
                loadTabData(activeTab);
            }, 30000);
            
            // Load initial data
            loadOverviewData();
        </script>
    </body>
    </html>
    """

# API Endpoints

@app.get("/api/overview")
async def get_overview():
    """Get system overview metrics"""
    try:
        # Get active models
        production_models = model_registry.list_models(status='production')
        
        # Get recent predictions
        recent_predictions = await prediction_logger.get_prediction_history(limit=10000)
        
        # Get active alerts
        active_alerts = alert_manager.get_alert_history(status='active', days=1)
        
        # Calculate overall health score
        overall_health = 0
        if production_models:
            health_scores = []
            for model in production_models:
                health = model_monitor.get_model_health(model['id'])
                health_scores.append(health['health_score'])
            overall_health = sum(health_scores) / len(health_scores) if health_scores else 50
        
        # Generate prediction volume data (mock for now)
        prediction_volume = {
            'labels': [f"{i}:00" for i in range(24)],
            'values': [150, 180, 220, 190, 210, 240, 280, 320, 290, 260, 230, 200, 
                      180, 160, 190, 220, 250, 280, 310, 290, 260, 230, 200, 170]
        }
        
        return {
            'overall_health_score': overall_health,
            'total_predictions_24h': len(recent_predictions),
            'active_models': len(production_models),
            'active_alerts': len(active_alerts),
            'prediction_volume': prediction_volume
        }
        
    except Exception as e:
        logger.error(f"Error getting overview: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/models", response_model=List[ModelOverviewResponse])
async def get_models():
    """Get all models with overview metrics"""
    try:
        models = model_registry.list_models()
        result = []
        
        for model in models:
            # Get health metrics
            health = model_monitor.get_model_health(model['id'])
            
            # Get recent prediction metrics
            metrics = await prediction_logger.get_model_performance_summary(
                model['model_version'], 24
            )
            
            result.append(ModelOverviewResponse(
                model_name=model['model_name'],
                current_version=model['model_version'],
                status=model['status'],
                health_score=health['health_score'],
                total_predictions=metrics['total_predictions'],
                avg_confidence=metrics['average_confidence'],
                avg_latency_ms=metrics['average_latency_ms'],
                error_rate=metrics['error_rate'],
                last_updated=model['created_at']
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"Error getting models: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/predictions/metrics")
async def get_prediction_metrics():
    """Get prediction performance metrics"""
    try:
        # Get production model
        production_model = model_registry.get_production_model("eye_disease_classifier")
        if not production_model:
            return {}
        
        # Get performance summary
        metrics = await prediction_logger.get_model_performance_summary(
            production_model['model_version'], 24
        )
        
        # Generate mock trend data
        performance_trend = {
            'labels': [f"{i}:00" for i in range(24)],
            'accuracy': [0.92, 0.93, 0.91, 0.94, 0.92, 0.93, 0.95, 0.94, 0.92, 0.93, 0.91, 0.92,
                        0.93, 0.94, 0.92, 0.93, 0.94, 0.95, 0.93, 0.92, 0.91, 0.92, 0.93, 0.94],
            'latency': [85, 88, 82, 90, 87, 89, 92, 88, 85, 86, 83, 84, 87, 89, 86, 88, 90, 92, 89, 87, 85, 84, 86, 88]
        }
        
        # Confidence distribution
        confidence_dist = {
            'labels': ['0.0-0.1', '0.1-0.2', '0.2-0.3', '0.3-0.4', '0.4-0.5', 
                      '0.5-0.6', '0.6-0.7', '0.7-0.8', '0.8-0.9', '0.9-1.0'],
            'values': [5, 8, 12, 15, 20, 35, 45, 68, 92, 110]
        }
        
        return {
            'performance_trend': performance_trend,
            'confidence_distribution': confidence_dist,
            'metrics': metrics
        }
        
    except Exception as e:
        logger.error(f"Error getting prediction metrics: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/experiments", response_model=List[ExperimentSummaryResponse])
async def get_experiments():
    """Get recent experiments"""
    try:
        experiments = experiment_tracker.list_experiments(limit=20)
        result = []
        
        for exp in experiments:
            # Get runs for this experiment
            runs = experiment_tracker.list_runs(exp['experiment_id'])
            
            # Find best run (by accuracy if available)
            best_run = None
            best_metric_value = None
            
            for run in runs:
                if run['metrics'] and 'accuracy' in run['metrics']:
                    accuracy = run['metrics']['accuracy']
                    if isinstance(accuracy, list) and accuracy:
                        latest_accuracy = accuracy[-1].get('value', 0)
                    elif isinstance(accuracy, (int, float)):
                        latest_accuracy = accuracy
                    else:
                        continue
                    
                    if best_metric_value is None or latest_accuracy > best_metric_value:
                        best_metric_value = latest_accuracy
                        best_run = run['run_id']
            
            result.append(ExperimentSummaryResponse(
                experiment_id=exp['experiment_id'],
                experiment_name=exp['experiment_name'],
                project_name=exp['project_name'],
                status=exp['status'],
                start_time=exp['start_time'],
                end_time=exp['end_time'],
                total_runs=len(runs),
                best_run_id=best_run,
                best_metric_value=best_metric_value
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"Error getting experiments: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/alerts/recent", response_model=List[AlertSummaryResponse])
async def get_recent_alerts(limit: int = Query(default=50, ge=1, le=200)):
    """Get recent alerts"""
    try:
        alerts = alert_manager.get_alert_history(days=7)
        
        result = []
        for alert in alerts[:limit]:
            # Get rule name
            rule = None
            rules = alert_manager.list_alert_rules()
            for r in rules:
                if r['id'] == alert['rule_id']:
                    rule = r
                    break
            
            result.append(AlertSummaryResponse(
                alert_id=alert['alert_id'],
                rule_name=rule['rule_name'] if rule else 'Unknown',
                severity=alert['severity'],
                message=alert['message'],
                triggered_at=alert['triggered_at'],
                status=alert['status'],
                metric_name=rule.get('metric_name') if rule else None,
                metric_value=alert['metric_value']
            ))
        
        return result
        
    except Exception as e:
        logger.error(f"Error getting recent alerts: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/retraining/history", response_model=List[RetrainingJobResponse])
async def get_retraining_history(limit: int = Query(default=20, ge=1, le=100)):
    """Get retraining job history"""
    try:
        jobs = retraining_pipeline.get_retraining_history(limit=limit)
        
        return [
            RetrainingJobResponse(
                job_id=job['job_id'],
                trigger_type=job['trigger_type'],
                trigger_reason=job['trigger_reason'],
                job_status=job['job_status'],
                started_at=job['started_at'],
                completed_at=job['completed_at'],
                deployment_decision=job['deployment_decision'],
                deployment_reason=job['deployment_reason']
            )
            for job in jobs
        ]
        
    except Exception as e:
        logger.error(f"Error getting retraining history: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/drift/detection")
async def get_drift_detection(model_id: int = Query(...)):
    """Get drift detection results for a model"""
    try:
        health = model_monitor.get_model_health(model_id, hours=24)
        
        return [
            DriftDetectionResponse(
                model_registry_id=model_id,
                drift_detected=health['latest_drift']['is_drift_detected'] if health['latest_drift'] else False,
                drift_score=health['latest_drift']['drift_score'] if health['latest_drift'] else 0.0,
                drift_type=health['latest_drift']['drift_type'] if health['latest_drift'] else 'none',
                feature_name=None,
                detection_timestamp=health['latest_drift']['timestamp'] if health['latest_drift'] else datetime.now(),
                baseline_distribution={},
                current_distribution={}
            )
        ]
        
    except Exception as e:
        logger.error(f"Error getting drift detection: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
