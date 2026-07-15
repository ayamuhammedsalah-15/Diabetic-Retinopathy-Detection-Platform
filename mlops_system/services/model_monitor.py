"""
Model Monitoring and Drift Detection Service
Real-time monitoring of model performance and data drift detection
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, DECIMAL, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
import numpy as np
import pandas as pd
from scipy import stats
from scipy.spatial.distance import jensenshannon
import logging
import asyncio
from dataclasses import dataclass
import json

logger = logging.getLogger(__name__)

Base = declarative_base()

class DataDriftMetric(Base):
    __tablename__ = 'data_drift_metrics'
    
    id = Column(Integer, primary_key=True)
    model_registry_id = Column(Integer, ForeignKey('model_registry.id'))
    detection_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    drift_type = Column(String(50), nullable=False)
    feature_name = Column(String(100))
    drift_score = Column(DECIMAL(8, 6))
    drift_threshold = Column(DECIMAL(8, 6))
    is_drift_detected = Column(Boolean, default=False)
    baseline_distribution = Column(JSON)
    current_distribution = Column(JSON)
    statistical_test = Column(String(50))
    p_value = Column(DECIMAL(10, 8))
    alert_sent = Column(Boolean, default=False)

class ModelPerformanceMonitoring(Base):
    __tablename__ = 'model_performance_monitoring'
    
    id = Column(Integer, primary_key=True)
    model_registry_id = Column(Integer, ForeignKey('model_registry.id'))
    monitoring_timestamp = Column(DateTime(timezone=True), server_default=func.now())
    time_window_minutes = Column(Integer, default=60)
    total_predictions = Column(Integer)
    successful_predictions = Column(Integer)
    failed_predictions = Column(Integer)
    average_confidence = Column(DECIMAL(5, 4))
    average_latency_ms = Column(Integer)
    prediction_distribution = Column(JSON)
    confidence_distribution = Column(JSON)
    error_rate = Column(DECIMAL(5, 4))
    throughput_predictions_per_minute = Column(DECIMAL(10, 2))

@dataclass
class DriftDetectionConfig:
    """Configuration for drift detection"""
    drift_threshold: float = 0.05
    statistical_test: str = 'ks'  # 'ks', 'chi2', 'jensen_shannon'
    monitoring_window_hours: int = 24
    baseline_window_hours: int = 168  # 1 week
    min_samples: int = 100
    features_to_monitor: List[str] = None
    alert_on_drift: bool = True

@dataclass
class MonitoringConfig:
    """Configuration for model monitoring"""
    performance_window_minutes: int = 60
    latency_threshold_ms: int = 1000
    confidence_threshold: float = 0.5
    error_rate_threshold: float = 0.1
    throughput_threshold_ppm: float = 10.0
    monitoring_interval_minutes: int = 5

class ModelMonitor:
    """Service for monitoring model performance and detecting drift"""
    
    def __init__(self, database_url: str):
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        
        # Configuration
        self.drift_config = DriftDetectionConfig()
        self.monitoring_config = MonitoringConfig()
        
        # Active monitoring tasks
        self.monitoring_tasks = {}
        
    def get_db(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    async def start_monitoring(self, model_registry_id: int, model_version: str):
        """Start monitoring a specific model"""
        if model_registry_id in self.monitoring_tasks:
            logger.warning(f"Monitoring already active for model {model_registry_id}")
            return
        
        task = asyncio.create_task(
            self._monitor_model_loop(model_registry_id, model_version)
        )
        self.monitoring_tasks[model_registry_id] = task
        logger.info(f"Started monitoring for model {model_version}")
    
    async def stop_monitoring(self, model_registry_id: int):
        """Stop monitoring a specific model"""
        if model_registry_id in self.monitoring_tasks:
            self.monitoring_tasks[model_registry_id].cancel()
            del self.monitoring_tasks[model_registry_id]
            logger.info(f"Stopped monitoring for model {model_registry_id}")
    
    async def _monitor_model_loop(self, model_registry_id: int, model_version: str):
        """Main monitoring loop for a model"""
        while True:
            try:
                # Update performance metrics
                await self._update_performance_metrics(model_registry_id)
                
                # Check for drift
                await self._check_data_drift(model_registry_id)
                
                # Wait for next monitoring cycle
                await asyncio.sleep(self.monitoring_config.monitoring_interval_minutes * 60)
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in monitoring loop for model {model_version}: {e}")
                await asyncio.sleep(60)  # Wait before retrying
    
    async def _update_performance_metrics(self, model_registry_id: int):
        """Update performance metrics for a model"""
        db = self.get_db()
        try:
            from sqlalchemy import func
            from datetime import timedelta
            
            # Get time window
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(minutes=self.monitoring_config.performance_window_minutes)
            
            # Query prediction logs
            from .prediction_logger import PredictionLog
            predictions = db.query(PredictionLog).filter(
                PredictionLog.model_registry_id == model_registry_id,
                PredictionLog.prediction_timestamp >= start_time,
                PredictionLog.prediction_timestamp <= end_time
            ).all()
            
            if not predictions:
                return
            
            # Calculate metrics
            total_predictions = len(predictions)
            successful_predictions = len([p for p in predictions if p.prediction_status == 'success'])
            failed_predictions = total_predictions - successful_predictions
            
            confidence_scores = [float(p.confidence_score) for p in predictions if p.confidence_score is not None]
            latencies = [p.inference_latency_ms for p in predictions if p.inference_latency_ms is not None]
            
            avg_confidence = np.mean(confidence_scores) if confidence_scores else 0
            avg_latency = int(np.mean(latencies)) if latencies else 0
            
            # Calculate prediction distribution
            prediction_dist = {}
            for pred in predictions:
                label = pred.prediction_label
                prediction_dist[label] = prediction_dist.get(label, 0) + 1
            
            # Calculate confidence distribution (histogram)
            confidence_dist = {}
            if confidence_scores:
                hist, bins = np.histogram(confidence_scores, bins=10, range=(0, 1))
                for i, count in enumerate(hist):
                    bin_range = f"{bins[i]:.1f}-{bins[i+1]:.1f}"
                    confidence_dist[bin_range] = int(count)
            
            error_rate = failed_predictions / total_predictions if total_predictions > 0 else 0
            throughput = total_predictions / self.monitoring_config.performance_window_minutes
            
            # Save metrics
            monitoring_record = ModelPerformanceMonitoring(
                model_registry_id=model_registry_id,
                monitoring_timestamp=end_time,
                time_window_minutes=self.monitoring_config.performance_window_minutes,
                total_predictions=total_predictions,
                successful_predictions=successful_predictions,
                failed_predictions=failed_predictions,
                average_confidence=avg_confidence,
                average_latency_ms=avg_latency,
                prediction_distribution=prediction_dist,
                confidence_distribution=confidence_dist,
                error_rate=error_rate,
                throughput_predictions_per_minute=throughput
            )
            
            db.add(monitoring_record)
            db.commit()
            
            # Check for performance alerts
            await self._check_performance_alerts(model_registry_id, {
                'avg_latency': avg_latency,
                'error_rate': error_rate,
                'throughput': throughput,
                'avg_confidence': avg_confidence
            })
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating performance metrics: {e}")
        finally:
            db.close()
    
    async def _check_data_drift(self, model_registry_id: int):
        """Check for data drift"""
        db = self.get_db()
        try:
            from datetime import timedelta
            
            # Get baseline data (older period)
            current_time = datetime.now(timezone.utc)
            baseline_start = current_time - timedelta(hours=self.drift_config.baseline_window_hours)
            baseline_end = current_time - timedelta(hours=self.drift_config.monitoring_window_hours)
            
            # Get current data (recent period)
            current_start = current_time - timedelta(hours=self.drift_config.monitoring_window_hours)
            current_end = current_time
            
            # Query prediction logs for both periods
            from .prediction_logger import PredictionLog
            
            baseline_data = db.query(PredictionLog).filter(
                PredictionLog.model_registry_id == model_registry_id,
                PredictionLog.prediction_timestamp >= baseline_start,
                PredictionLog.prediction_timestamp <= baseline_end,
                PredictionLog.prediction_status == 'success'
            ).all()
            
            current_data = db.query(PredictionLog).filter(
                PredictionLog.model_registry_id == model_registry_id,
                PredictionLog.prediction_timestamp >= current_start,
                PredictionLog.prediction_timestamp <= current_end,
                PredictionLog.prediction_status == 'success'
            ).all()
            
            if len(baseline_data) < self.drift_config.min_samples or len(current_data) < self.drift_config.min_samples:
                logger.info(f"Insufficient data for drift detection. Baseline: {len(baseline_data)}, Current: {len(current_data)}")
                return
            
            # Extract features for comparison
            baseline_features = self._extract_features(baseline_data)
            current_features = self._extract_features(current_data)
            
            # Check drift for each feature
            drift_detected = False
            for feature_name in baseline_features.keys():
                if feature_name not in current_features:
                    continue
                
                baseline_values = baseline_features[feature_name]
                current_values = current_features[feature_name]
                
                drift_result = self._calculate_drift(
                    baseline_values, 
                    current_values, 
                    feature_name
                )
                
                if drift_result['is_drift_detected']:
                    drift_detected = True
                
                # Save drift metric
                drift_metric = DataDriftMetric(
                    model_registry_id=model_registry_id,
                    drift_type='feature_drift',
                    feature_name=feature_name,
                    drift_score=drift_result['drift_score'],
                    drift_threshold=self.drift_config.drift_threshold,
                    is_drift_detected=drift_result['is_drift_detected'],
                    baseline_distribution=drift_result['baseline_dist'],
                    current_distribution=drift_result['current_dist'],
                    statistical_test=drift_result['test_used'],
                    p_value=drift_result['p_value'],
                    alert_sent=False
                )
                
                db.add(drift_metric)
            
            # Check prediction distribution drift
            pred_drift_result = self._check_prediction_distribution_drift(
                baseline_data, current_data
            )
            
            if pred_drift_result['is_drift_detected']:
                drift_detected = True
            
            pred_drift_metric = DataDriftMetric(
                model_registry_id=model_registry_id,
                drift_type='prediction_drift',
                drift_score=pred_drift_result['drift_score'],
                drift_threshold=self.drift_config.drift_threshold,
                is_drift_detected=pred_drift_result['is_drift_detected'],
                baseline_distribution=pred_drift_result['baseline_dist'],
                current_distribution=pred_drift_result['current_dist'],
                statistical_test=pred_drift_result['test_used'],
                p_value=pred_drift_result['p_value'],
                alert_sent=False
            )
            
            db.add(pred_drift_metric)
            db.commit()
            
            # Trigger alerts if drift detected
            if drift_detected and self.drift_config.alert_on_drift:
                await self._trigger_drift_alert(model_registry_id, drift_detected)
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error checking data drift: {e}")
        finally:
            db.close()
    
    def _extract_features(self, predictions: List) -> Dict[str, List[float]]:
        """Extract features from prediction logs"""
        features = {}
        
        # Confidence scores
        confidence_scores = [float(p.confidence_score) for p in predictions if p.confidence_score is not None]
        if confidence_scores:
            features['confidence_score'] = confidence_scores
        
        # Latency
        latencies = [p.inference_latency_ms for p in predictions if p.inference_latency_ms is not None]
        if latencies:
            features['latency_ms'] = latencies
        
        # Extract additional features from input_features if available
        for pred in predictions:
            if pred.input_features:
                for key, value in pred.input_features.items():
                    if isinstance(value, (int, float)):
                        if key not in features:
                            features[key] = []
                        features[key].append(float(value))
        
        return features
    
    def _calculate_drift(self, baseline: List[float], current: List[float], 
                        feature_name: str) -> Dict[str, Any]:
        """Calculate drift between baseline and current distributions"""
        
        baseline = np.array(baseline)
        current = np.array(current)
        
        result = {
            'feature_name': feature_name,
            'drift_score': 0.0,
            'is_drift_detected': False,
            'test_used': self.drift_config.statistical_test,
            'p_value': 1.0,
            'baseline_dist': {},
            'current_dist': {}
        }
        
        try:
            if self.drift_config.statistical_test == 'ks':
                # Kolmogorov-Smirnov test
                statistic, p_value = stats.ks_2samp(baseline, current)
                result['drift_score'] = float(statistic)
                result['p_value'] = float(p_value)
                result['is_drift_detected'] = p_value < self.drift_config.drift_threshold
                
            elif self.drift_config.statistical_test == 'jensen_shannon':
                # Jensen-Shannon divergence
                # Create histograms
                bins = 50
                hist_baseline, bin_edges = np.histogram(baseline, bins=bins, density=True)
                hist_current, _ = np.histogram(current, bins=bin_edges, density=True)
                
                # Add small epsilon to avoid division by zero
                epsilon = 1e-10
                hist_baseline = hist_baseline + epsilon
                hist_current = hist_current + epsilon
                
                # Normalize
                hist_baseline = hist_baseline / np.sum(hist_baseline)
                hist_current = hist_current / np.sum(hist_current)
                
                # Calculate JS divergence
                js_div = jensenshannon(hist_baseline, hist_current)
                result['drift_score'] = float(js_div)
                result['is_drift_detected'] = js_div > self.drift_config.drift_threshold
                result['p_value'] = None
            
            # Store distribution statistics
            result['baseline_dist'] = {
                'mean': float(np.mean(baseline)),
                'std': float(np.std(baseline)),
                'min': float(np.min(baseline)),
                'max': float(np.max(baseline)),
                'count': len(baseline)
            }
            
            result['current_dist'] = {
                'mean': float(np.mean(current)),
                'std': float(np.std(current)),
                'min': float(np.min(current)),
                'max': float(np.max(current)),
                'count': len(current)
            }
            
        except Exception as e:
            logger.error(f"Error calculating drift for {feature_name}: {e}")
        
        return result
    
    def _check_prediction_distribution_drift(self, baseline_data: List, current_data: List) -> Dict[str, Any]:
        """Check drift in prediction label distribution"""
        
        # Get prediction distributions
        baseline_labels = [p.prediction_label for p in baseline_data]
        current_labels = [p.prediction_label for p in current_data]
        
        # Get unique labels
        all_labels = list(set(baseline_labels + current_labels))
        
        # Create frequency distributions
        baseline_counts = {label: baseline_labels.count(label) for label in all_labels}
        current_counts = {label: current_labels.count(label) for label in all_labels}
        
        # Convert to probability distributions
        baseline_total = sum(baseline_counts.values())
        current_total = sum(current_counts.values())
        
        baseline_probs = [baseline_counts[label] / baseline_total for label in all_labels]
        current_probs = [current_counts[label] / current_total for label in all_labels]
        
        # Calculate Jensen-Shannon divergence
        epsilon = 1e-10
        baseline_probs = np.array(baseline_probs) + epsilon
        current_probs = np.array(current_probs) + epsilon
        
        js_div = jensenshannon(baseline_probs, current_probs)
        
        return {
            'drift_score': float(js_div),
            'is_drift_detected': js_div > self.drift_config.drift_threshold,
            'test_used': 'jensen_shannon',
            'p_value': None,
            'baseline_dist': baseline_counts,
            'current_dist': current_counts
        }
    
    async def _check_performance_alerts(self, model_registry_id: int, metrics: Dict[str, float]):
        """Check for performance-related alerts"""
        alerts = []
        
        # Latency alert
        if metrics['avg_latency'] > self.monitoring_config.latency_threshold_ms:
            alerts.append({
                'type': 'latency',
                'severity': 'medium',
                'message': f"High latency detected: {metrics['avg_latency']}ms",
                'value': metrics['avg_latency'],
                'threshold': self.monitoring_config.latency_threshold_ms
            })
        
        # Error rate alert
        if metrics['error_rate'] > self.monitoring_config.error_rate_threshold:
            alerts.append({
                'type': 'error_rate',
                'severity': 'high',
                'message': f"High error rate detected: {metrics['error_rate']:.2%}",
                'value': metrics['error_rate'],
                'threshold': self.monitoring_config.error_rate_threshold
            })
        
        # Low throughput alert
        if metrics['throughput'] < self.monitoring_config.throughput_threshold_ppm:
            alerts.append({
                'type': 'throughput',
                'severity': 'low',
                'message': f"Low throughput detected: {metrics['throughput']:.2f} predictions/minute",
                'value': metrics['throughput'],
                'threshold': self.monitoring_config.throughput_threshold_ppm
            })
        
        # Low confidence alert
        if metrics['avg_confidence'] < self.monitoring_config.confidence_threshold:
            alerts.append({
                'type': 'confidence',
                'severity': 'medium',
                'message': f"Low average confidence detected: {metrics['avg_confidence']:.2f}",
                'value': metrics['avg_confidence'],
                'threshold': self.monitoring_config.confidence_threshold
            })
        
        # Trigger alerts
        for alert in alerts:
            await self._trigger_performance_alert(model_registry_id, alert)
    
    async def _trigger_drift_alert(self, model_registry_id: int, drift_detected: bool):
        """Trigger drift detection alert"""
        # This would integrate with the alerting system
        logger.warning(f"Data drift detected for model {model_registry_id}")
        # Implementation would call alerting service
    
    async def _trigger_performance_alert(self, model_registry_id: int, alert: Dict[str, Any]):
        """Trigger performance alert"""
        # This would integrate with the alerting system
        logger.warning(f"Performance alert for model {model_registry_id}: {alert['message']}")
        # Implementation would call alerting service
    
    def get_model_health(self, model_registry_id: int, hours: int = 24) -> Dict[str, Any]:
        """Get comprehensive health status for a model"""
        db = self.get_db()
        try:
            from datetime import timedelta
            
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(hours=hours)
            
            # Get recent performance metrics
            performance_metrics = db.query(ModelPerformanceMonitoring).filter(
                ModelPerformanceMonitoring.model_registry_id == model_registry_id,
                ModelPerformanceMonitoring.monitoring_timestamp >= start_time
            ).order_by(ModelPerformanceMonitoring.monitoring_timestamp.desc()).all()
            
            # Get recent drift metrics
            drift_metrics = db.query(DataDriftMetric).filter(
                DataDriftMetric.model_registry_id == model_registry_id,
                DataDriftMetric.detection_timestamp >= start_time
            ).order_by(DataDriftMetric.detection_timestamp.desc()).all()
            
            # Calculate health score
            health_score = self._calculate_health_score(performance_metrics, drift_metrics)
            
            # Get latest metrics
            latest_performance = performance_metrics[0] if performance_metrics else None
            latest_drift = drift_metrics[0] if drift_metrics else None
            
            return {
                'model_registry_id': model_registry_id,
                'health_score': health_score,
                'status': self._get_health_status(health_score),
                'latest_performance': {
                    'timestamp': latest_performance.monitoring_timestamp,
                    'avg_latency_ms': latest_performance.average_latency_ms,
                    'error_rate': float(latest_performance.error_rate),
                    'throughput_ppm': float(latest_performance.throughput_predictions_per_minute),
                    'avg_confidence': float(latest_performance.average_confidence)
                } if latest_performance else None,
                'latest_drift': {
                    'timestamp': latest_drift.detection_timestamp,
                    'drift_score': float(latest_drift.drift_score),
                    'drift_type': latest_drift.drift_type,
                    'is_drift_detected': latest_drift.is_drift_detected
                } if latest_drift else None,
                'performance_trend': self._calculate_performance_trend(performance_metrics),
                'drift_summary': self._summarize_drift(drift_metrics)
            }
            
        finally:
            db.close()
    
    def _calculate_health_score(self, performance_metrics: List, drift_metrics: List) -> float:
        """Calculate overall health score (0-100)"""
        if not performance_metrics:
            return 50.0  # Neutral score if no data
        
        latest_perf = performance_metrics[0]
        
        # Base score from performance
        score = 100.0
        
        # Penalize high error rate
        error_rate = float(latest_perf.error_rate)
        score -= error_rate * 100  # 1% error rate = -1 point
        
        # Penalize high latency
        latency = latest_perf.average_latency_ms
        if latency > 1000:  # > 1 second
            score -= (latency - 1000) / 100  # Extra 100ms = -1 point
        
        # Penalize low confidence
        confidence = float(latest_perf.average_confidence)
        if confidence < 0.7:
            score -= (0.7 - confidence) * 50  # 0.1 confidence = -5 points
        
        # Penalize drift
        recent_drift = [d for d in drift_metrics if d.is_drift_detected]
        if recent_drift:
            score -= len(recent_drift) * 10  # Each drift detection = -10 points
        
        return max(0.0, min(100.0, score))
    
    def _get_health_status(self, health_score: float) -> str:
        """Get health status from score"""
        if health_score >= 90:
            return 'excellent'
        elif health_score >= 75:
            return 'good'
        elif health_score >= 60:
            return 'fair'
        elif health_score >= 40:
            return 'poor'
        else:
            return 'critical'
    
    def _calculate_performance_trend(self, metrics: List) -> str:
        """Calculate performance trend"""
        if len(metrics) < 2:
            return 'stable'
        
        latest = metrics[0]
        previous = metrics[1]
        
        # Compare error rates
        latest_error = float(latest.error_rate)
        previous_error = float(previous.error_rate)
        
        if latest_error < previous_error * 0.9:
            return 'improving'
        elif latest_error > previous_error * 1.1:
            return 'degrading'
        else:
            return 'stable'
    
    def _summarize_drift(self, drift_metrics: List) -> Dict[str, Any]:
        """Summarize drift metrics"""
        if not drift_metrics:
            return {'total_drifts': 0, 'drift_types': []}
        
        drift_detected = [d for d in drift_metrics if d.is_drift_detected]
        drift_types = list(set(d.drift_type for d in drift_detected))
        
        return {
            'total_drifts': len(drift_detected),
            'drift_types': drift_types,
            'latest_drift_score': float(drift_detected[0].drift_score) if drift_detected else 0.0
        }
