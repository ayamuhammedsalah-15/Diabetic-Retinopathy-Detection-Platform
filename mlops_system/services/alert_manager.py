"""
Alerting and Notification System
Comprehensive alerting for MLOps events with multiple notification channels
"""

from datetime import datetime, timezone, timedelta
from typing import Dict, Any, List, Optional, Callable
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean, DECIMAL, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.postgresql import UUID, ARRAY
from sqlalchemy.sql import func
import uuid
import asyncio
import logging
from dataclasses import dataclass, asdict
from enum import Enum
import json
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
from abc import ABC, abstractmethod

logger = logging.getLogger(__name__)

Base = declarative_base()

class AlertRule(Base):
    __tablename__ = 'alert_rules'
    
    id = Column(Integer, primary_key=True)
    rule_name = Column(String(255), unique=True, nullable=False)
    rule_type = Column(String(50), nullable=False)
    metric_name = Column(String(100))
    threshold_value = Column(DECIMAL(10, 6))
    comparison_operator = Column(String(10))
    time_window_minutes = Column(Integer)
    severity = Column(String(20))
    is_active = Column(Boolean, default=True)
    notification_channels = Column(ARRAY(String))
    cooldown_minutes = Column(Integer, default=60)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

class AlertHistory(Base):
    __tablename__ = 'alert_history'
    
    id = Column(Integer, primary_key=True)
    alert_id = Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True)
    rule_id = Column(Integer)
    triggered_at = Column(DateTime(timezone=True), server_default=func.now())
    resolved_at = Column(DateTime(timezone=True))
    severity = Column(String(20))
    message = Column(Text)
    metric_value = Column(DECIMAL(10, 6))
    threshold_value = Column(DECIMAL(10, 6))
    status = Column(String(20), default='active')
    acknowledged_by = Column(String(255))
    resolution_notes = Column(Text)

class AlertSeverity(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class AlertStatus(Enum):
    ACTIVE = "active"
    RESOLVED = "resolved"
    ACKNOWLEDGED = "acknowledged"

class ComparisonOperator(Enum):
    GREATER_THAN = ">"
    LESS_THAN = "<"
    GREATER_EQUAL = ">="
    LESS_EQUAL = "<="
    EQUAL = "="
    NOT_EQUAL = "!="

@dataclass
class AlertConfig:
    """Configuration for alert rules"""
    rule_name: str
    rule_type: str
    metric_name: str
    threshold_value: float
    comparison_operator: ComparisonOperator
    severity: AlertSeverity
    notification_channels: List[str]
    time_window_minutes: int = 5
    cooldown_minutes: int = 60

@dataclass
class NotificationChannel:
    """Configuration for notification channels"""
    name: str
    type: str  # 'email', 'slack', 'webhook', 'sms'
    config: Dict[str, Any]
    enabled: bool = True

class NotificationProvider(ABC):
    """Abstract base class for notification providers"""
    
    @abstractmethod
    async def send_notification(self, message: str, severity: AlertSeverity, 
                              context: Dict[str, Any]) -> bool:
        """Send notification through this provider"""
        pass

class EmailNotificationProvider(NotificationProvider):
    """Email notification provider"""
    
    def __init__(self, smtp_server: str, smtp_port: int, username: str, 
                 password: str, from_email: str):
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.username = username
        self.password = password
        self.from_email = from_email
    
    async def send_notification(self, message: str, severity: AlertSeverity, 
                              context: Dict[str, Any]) -> bool:
        """Send email notification"""
        try:
            # Create message
            msg = MIMEMultipart()
            msg['From'] = self.from_email
            msg['To'] = ', '.join(context.get('recipients', []))
            msg['Subject'] = f"[{severity.value.upper()}] MLOps Alert: {context.get('rule_name', 'Unknown')}"
            
            # Create HTML body
            body = self._create_email_body(message, severity, context)
            msg.attach(MIMEText(body, 'html'))
            
            # Send email
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.username, self.password)
                server.send_message(msg)
            
            logger.info(f"Email notification sent: {context.get('rule_name')}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send email notification: {e}")
            return False
    
    def _create_email_body(self, message: str, severity: AlertSeverity, 
                          context: Dict[str, Any]) -> str:
        """Create HTML email body"""
        severity_colors = {
            AlertSeverity.LOW: "#28a745",
            AlertSeverity.MEDIUM: "#ffc107", 
            AlertSeverity.HIGH: "#fd7e14",
            AlertSeverity.CRITICAL: "#dc3545"
        }
        
        color = severity_colors.get(severity, "#6c757d")
        
        html = f"""
        <html>
        <body>
            <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
                <div style="background-color: {color}; color: white; padding: 20px; text-align: center;">
                    <h1 style="margin: 0;">MLOps Alert</h1>
                    <p style="margin: 5px 0 0 0;">Severity: {severity.value.upper()}</p>
                </div>
                
                <div style="padding: 20px; background-color: #f8f9fa;">
                    <h2>{context.get('rule_name', 'Unknown Alert')}</h2>
                    <p><strong>Message:</strong> {message}</p>
                    <p><strong>Triggered at:</strong> {context.get('triggered_at', 'Unknown')}</p>
                    
                    {f'<p><strong>Metric:</strong> {context.get("metric_name", "Unknown")}</p>' if context.get('metric_name') else ''}
                    {f'<p><strong>Current Value:</strong> {context.get("metric_value", "Unknown")}</p>' if context.get('metric_value') is not None else ''}
                    {f'<p><strong>Threshold:</strong> {context.get("threshold_value", "Unknown")}</p>' if context.get('threshold_value') is not None else ''}
                    
                    {f'<div style="background-color: #e9ecef; padding: 10px; border-radius: 5px;"><p><strong>Additional Context:</strong></p><pre>{json.dumps(context.get("additional_context", {}), indent=2)}</pre></div>' if context.get('additional_context') else ''}
                </div>
                
                <div style="padding: 20px; background-color: #ffffff; border-top: 1px solid #dee2e6;">
                    <p style="color: #6c757d; font-size: 12px;">
                        This alert was generated by the MLOps system.<br>
                        If you believe this is an error, please contact your MLOps administrator.
                    </p>
                </div>
            </div>
        </body>
        </html>
        """
        
        return html

class SlackNotificationProvider(NotificationProvider):
    """Slack notification provider"""
    
    def __init__(self, webhook_url: str, channel: str = None):
        self.webhook_url = webhook_url
        self.channel = channel
    
    async def send_notification(self, message: str, severity: AlertSeverity, 
                              context: Dict[str, Any]) -> bool:
        """Send Slack notification"""
        try:
            # Determine Slack emoji based on severity
            severity_emojis = {
                AlertSeverity.LOW: ":large_green_circle:",
                AlertSeverity.MEDIUM: ":large_yellow_circle:",
                AlertSeverity.HIGH: ":large_orange_circle:",
                AlertSeverity.CRITICAL: ":red_circle:"
            }
            
            emoji = severity_emojis.get(severity, ":white_circle:")
            
            # Create Slack payload
            payload = {
                "text": f"{emoji} MLOps Alert: {context.get('rule_name', 'Unknown')}",
                "attachments": [
                    {
                        "color": self._get_slack_color(severity),
                        "fields": [
                            {
                                "title": "Message",
                                "value": message,
                                "short": False
                            },
                            {
                                "title": "Severity",
                                "value": severity.value.upper(),
                                "short": True
                            },
                            {
                                "title": "Triggered At",
                                "value": context.get('triggered_at', 'Unknown'),
                                "short": True
                            }
                        ]
                    }
                ]
            }
            
            # Add metric information if available
            if context.get('metric_name'):
                payload["attachments"][0]["fields"].extend([
                    {
                        "title": "Metric",
                        "value": context['metric_name'],
                        "short": True
                    },
                    {
                        "title": "Value",
                        "value": str(context.get('metric_value', 'Unknown')),
                        "short": True
                    }
                ])
            
            # Add channel if specified
            if self.channel:
                payload["channel"] = self.channel
            
            # Send to Slack
            response = requests.post(self.webhook_url, json=payload, timeout=10)
            response.raise_for_status()
            
            logger.info(f"Slack notification sent: {context.get('rule_name')}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send Slack notification: {e}")
            return False
    
    def _get_slack_color(self, severity: AlertSeverity) -> str:
        """Get Slack color for severity"""
        colors = {
            AlertSeverity.LOW: "good",
            AlertSeverity.MEDIUM: "warning",
            AlertSeverity.HIGH: "danger",
            AlertSeverity.CRITICAL: "danger"
        }
        return colors.get(severity, "warning")

class WebhookNotificationProvider(NotificationProvider):
    """Webhook notification provider"""
    
    def __init__(self, webhook_url: str, headers: Dict[str, str] = None):
        self.webhook_url = webhook_url
        self.headers = headers or {}
    
    async def send_notification(self, message: str, severity: AlertSeverity, 
                              context: Dict[str, Any]) -> bool:
        """Send webhook notification"""
        try:
            payload = {
                "alert": {
                    "message": message,
                    "severity": severity.value,
                    "rule_name": context.get('rule_name'),
                    "triggered_at": context.get('triggered_at'),
                    "metric_name": context.get('metric_name'),
                    "metric_value": context.get('metric_value'),
                    "threshold_value": context.get('threshold_value'),
                    "additional_context": context.get('additional_context', {})
                }
            }
            
            response = requests.post(
                self.webhook_url, 
                json=payload, 
                headers=self.headers,
                timeout=10
            )
            response.raise_for_status()
            
            logger.info(f"Webhook notification sent: {context.get('rule_name')}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to send webhook notification: {e}")
            return False

class AlertManager:
    """Main alert management system"""
    
    def __init__(self, database_url: str):
        self.engine = create_engine(database_url)
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)
        
        # Notification providers
        self.notification_providers = {}
        
        # Alert cooldown tracking
        self.alert_cooldowns = {}
        
        # Background monitoring task
        self.monitoring_task = None
    
    def get_db(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def register_notification_provider(self, name: str, provider: NotificationProvider):
        """Register a notification provider"""
        self.notification_providers[name] = provider
        logger.info(f"Registered notification provider: {name}")
    
    def add_email_provider(self, name: str, smtp_server: str, smtp_port: int, 
                          username: str, password: str, from_email: str):
        """Add email notification provider"""
        provider = EmailNotificationProvider(
            smtp_server, smtp_port, username, password, from_email
        )
        self.register_notification_provider(name, provider)
    
    def add_slack_provider(self, name: str, webhook_url: str, channel: str = None):
        """Add Slack notification provider"""
        provider = SlackNotificationProvider(webhook_url, channel)
        self.register_notification_provider(name, provider)
    
    def add_webhook_provider(self, name: str, webhook_url: str, headers: Dict[str, str] = None):
        """Add webhook notification provider"""
        provider = WebhookNotificationProvider(webhook_url, headers)
        self.register_notification_provider(name, provider)
    
    def create_alert_rule(self, config: AlertConfig) -> int:
        """Create a new alert rule"""
        db = self.get_db()
        try:
            rule = AlertRule(
                rule_name=config.rule_name,
                rule_type=config.rule_type,
                metric_name=config.metric_name,
                threshold_value=config.threshold_value,
                comparison_operator=config.comparison_operator.value,
                time_window_minutes=config.time_window_minutes,
                severity=config.severity.value,
                notification_channels=config.notification_channels,
                cooldown_minutes=config.cooldown_minutes
            )
            
            db.add(rule)
            db.commit()
            db.refresh(rule)
            
            logger.info(f"Created alert rule: {config.rule_name}")
            return rule.id
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error creating alert rule: {e}")
            raise
        finally:
            db.close()
    
    def update_alert_rule(self, rule_id: int, config: AlertConfig) -> bool:
        """Update an existing alert rule"""
        db = self.get_db()
        try:
            rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
            if not rule:
                return False
            
            rule.rule_name = config.rule_name
            rule.rule_type = config.rule_type
            rule.metric_name = config.metric_name
            rule.threshold_value = config.threshold_value
            rule.comparison_operator = config.comparison_operator.value
            rule.time_window_minutes = config.time_window_minutes
            rule.severity = config.severity.value
            rule.notification_channels = config.notification_channels
            rule.cooldown_minutes = config.cooldown_minutes
            rule.updated_at = datetime.now(timezone.utc)
            
            db.commit()
            
            logger.info(f"Updated alert rule: {config.rule_name}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error updating alert rule: {e}")
            return False
        finally:
            db.close()
    
    def delete_alert_rule(self, rule_id: int) -> bool:
        """Delete an alert rule"""
        db = self.get_db()
        try:
            rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
            if not rule:
                return False
            
            db.delete(rule)
            db.commit()
            
            logger.info(f"Deleted alert rule: {rule.rule_name}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error deleting alert rule: {e}")
            return False
        finally:
            db.close()
    
    def list_alert_rules(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """List alert rules"""
        db = self.get_db()
        try:
            query = db.query(AlertRule)
            
            if active_only:
                query = query.filter(AlertRule.is_active == True)
            
            rules = query.order_by(AlertRule.created_at.desc()).all()
            
            return [
                {
                    'id': rule.id,
                    'rule_name': rule.rule_name,
                    'rule_type': rule.rule_type,
                    'metric_name': rule.metric_name,
                    'threshold_value': float(rule.threshold_value),
                    'comparison_operator': rule.comparison_operator,
                    'time_window_minutes': rule.time_window_minutes,
                    'severity': rule.severity,
                    'is_active': rule.is_active,
                    'notification_channels': rule.notification_channels,
                    'cooldown_minutes': rule.cooldown_minutes,
                    'created_at': rule.created_at,
                    'updated_at': rule.updated_at
                }
                for rule in rules
            ]
            
        finally:
            db.close()
    
    async def check_metric_threshold(self, metric_name: str, metric_value: float, 
                                   context: Dict[str, Any] = None):
        """Check if metric value triggers any alert rules"""
        db = self.get_db()
        try:
            # Get active rules for this metric
            rules = db.query(AlertRule).filter(
                AlertRule.metric_name == metric_name,
                AlertRule.is_active == True
            ).all()
            
            for rule in rules:
                # Check cooldown
                if self._is_in_cooldown(rule.id):
                    continue
                
                # Check threshold
                if self._evaluate_threshold(rule, metric_value):
                    await self._trigger_alert(rule, metric_value, context)
            
        finally:
            db.close()
    
    def _evaluate_threshold(self, rule: AlertRule, metric_value: float) -> bool:
        """Evaluate if metric value triggers the rule"""
        threshold = float(rule.threshold_value)
        
        if rule.comparison_operator == ComparisonOperator.GREATER_THAN.value:
            return metric_value > threshold
        elif rule.comparison_operator == ComparisonOperator.LESS_THAN.value:
            return metric_value < threshold
        elif rule.comparison_operator == ComparisonOperator.GREATER_EQUAL.value:
            return metric_value >= threshold
        elif rule.comparison_operator == ComparisonOperator.LESS_EQUAL.value:
            return metric_value <= threshold
        elif rule.comparison_operator == ComparisonOperator.EQUAL.value:
            return abs(metric_value - threshold) < 1e-9
        elif rule.comparison_operator == ComparisonOperator.NOT_EQUAL.value:
            return abs(metric_value - threshold) >= 1e-9
        
        return False
    
    def _is_in_cooldown(self, rule_id: int) -> bool:
        """Check if rule is in cooldown period"""
        if rule_id not in self.alert_cooldowns:
            return False
        
        last_alert_time = self.alert_cooldowns[rule_id]
        
        db = self.get_db()
        try:
            rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
            if not rule:
                return False
            
            cooldown_end = last_alert_time + timedelta(minutes=rule.cooldown_minutes)
            return datetime.now(timezone.utc) < cooldown_end
            
        finally:
            db.close()
    
    async def _trigger_alert(self, rule: AlertRule, metric_value: float, 
                           context: Dict[str, Any]):
        """Trigger an alert"""
        
        # Create alert message
        message = self._create_alert_message(rule, metric_value, context)
        
        # Create alert context
        alert_context = {
            'rule_name': rule.rule_name,
            'rule_type': rule.rule_type,
            'metric_name': rule.metric_name,
            'metric_value': metric_value,
            'threshold_value': float(rule.threshold_value),
            'triggered_at': datetime.now(timezone.utc).isoformat(),
            'additional_context': context or {}
        }
        
        # Save alert to database
        await self._save_alert_to_db(rule, metric_value, message)
        
        # Send notifications
        await self._send_notifications(rule, message, alert_context)
        
        # Update cooldown
        self.alert_cooldowns[rule.id] = datetime.now(timezone.utc)
        
        logger.warning(f"Alert triggered: {rule.rule_name} - {message}")
    
    def _create_alert_message(self, rule: AlertRule, metric_value: float, 
                           context: Dict[str, Any]) -> str:
        """Create alert message"""
        
        operator_symbols = {
            ComparisonOperator.GREATER_THAN.value: ">",
            ComparisonOperator.LESS_THAN.value: "<",
            ComparisonOperator.GREATER_EQUAL.value: ">=",
            ComparisonOperator.LESS_EQUAL.value: "<=",
            ComparisonOperator.EQUAL.value: "=",
            ComparisonOperator.NOT_EQUAL.value: "!="
        }
        
        operator = operator_symbols.get(rule.comparison_operator, rule.comparison_operator)
        
        base_message = f"{rule.metric_name} {operator} {rule.threshold_value} (current: {metric_value})"
        
        # Add context-specific information
        if context:
            if 'model_name' in context:
                base_message = f"Model '{context['model_name']}': {base_message}"
            elif 'job_id' in context:
                base_message = f"Retraining job {context['job_id']}: {base_message}"
        
        return base_message
    
    async def _save_alert_to_db(self, rule: AlertRule, metric_value: float, message: str):
        """Save alert to database"""
        db = self.get_db()
        try:
            alert = AlertHistory(
                rule_id=rule.id,
                severity=rule.severity,
                message=message,
                metric_value=metric_value,
                threshold_value=rule.threshold_value,
                status=AlertStatus.ACTIVE.value
            )
            
            db.add(alert)
            db.commit()
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error saving alert to database: {e}")
        finally:
            db.close()
    
    async def _send_notifications(self, rule: AlertRule, message: str, 
                                 context: Dict[str, Any]):
        """Send notifications through configured channels"""
        
        severity = AlertSeverity(rule.severity)
        
        for channel_name in rule.notification_channels:
            if channel_name in self.notification_providers:
                provider = self.notification_providers[channel_name]
                
                try:
                    await provider.send_notification(message, severity, context)
                except Exception as e:
                    logger.error(f"Failed to send notification via {channel_name}: {e}")
    
    def get_alert_history(self, rule_id: Optional[int] = None, 
                          days: int = 7, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Get alert history"""
        db = self.get_db()
        try:
            from datetime import timedelta
            
            start_date = datetime.now(timezone.utc) - timedelta(days=days)
            
            query = db.query(AlertHistory).filter(
                AlertHistory.triggered_at >= start_date
            )
            
            if rule_id:
                query = query.filter(AlertHistory.rule_id == rule_id)
            
            if status:
                query = query.filter(AlertHistory.status == status)
            
            alerts = query.order_by(AlertHistory.triggered_at.desc()).all()
            
            return [
                {
                    'alert_id': str(alert.alert_id),
                    'rule_id': alert.rule_id,
                    'triggered_at': alert.triggered_at,
                    'resolved_at': alert.resolved_at,
                    'severity': alert.severity,
                    'message': alert.message,
                    'metric_value': float(alert.metric_value) if alert.metric_value else None,
                    'threshold_value': float(alert.threshold_value) if alert.threshold_value else None,
                    'status': alert.status,
                    'acknowledged_by': alert.acknowledged_by,
                    'resolution_notes': alert.resolution_notes
                }
                for alert in alerts
            ]
            
        finally:
            db.close()
    
    async def acknowledge_alert(self, alert_id: str, acknowledged_by: str) -> bool:
        """Acknowledge an alert"""
        db = self.get_db()
        try:
            alert = db.query(AlertHistory).filter(
                AlertHistory.alert_id == uuid.UUID(alert_id)
            ).first()
            
            if not alert or alert.status != AlertStatus.ACTIVE.value:
                return False
            
            alert.status = AlertStatus.ACKNOWLEDGED.value
            alert.acknowledged_by = acknowledged_by
            
            db.commit()
            
            logger.info(f"Alert {alert_id} acknowledged by {acknowledged_by}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error acknowledging alert: {e}")
            return False
        finally:
            db.close()
    
    async def resolve_alert(self, alert_id: str, resolved_by: str, 
                          resolution_notes: str = None) -> bool:
        """Resolve an alert"""
        db = self.get_db()
        try:
            alert = db.query(AlertHistory).filter(
                AlertHistory.alert_id == uuid.UUID(alert_id)
            ).first()
            
            if not alert or alert.status == AlertStatus.RESOLVED.value:
                return False
            
            alert.status = AlertStatus.RESOLVED.value
            alert.resolved_at = datetime.now(timezone.utc)
            alert.resolution_notes = resolution_notes
            
            db.commit()
            
            logger.info(f"Alert {alert_id} resolved by {resolved_by}")
            return True
            
        except Exception as e:
            db.rollback()
            logger.error(f"Error resolving alert: {e}")
            return False
        finally:
            db.close()
    
    def get_alert_statistics(self, days: int = 30) -> Dict[str, Any]:
        """Get alert statistics"""
        db = self.get_db()
        try:
            from datetime import timedelta
            
            start_date = datetime.now(timezone.utc) - timedelta(days=days)
            
            alerts = db.query(AlertHistory).filter(
                AlertHistory.triggered_at >= start_date
            ).all()
            
            total_alerts = len(alerts)
            active_alerts = len([a for a in alerts if a.status == AlertStatus.ACTIVE.value])
            resolved_alerts = len([a for a in alerts if a.status == AlertStatus.RESOLVED.value])
            acknowledged_alerts = len([a for a in alerts if a.status == AlertStatus.ACKNOWLEDGED.value])
            
            # Severity distribution
            severity_distribution = {}
            for alert in alerts:
                severity = alert.severity
                severity_distribution[severity] = severity_distribution.get(severity, 0) + 1
            
            # Rule distribution
            rule_distribution = {}
            for alert in alerts:
                rule_id = alert.rule_id
                rule_distribution[rule_id] = rule_distribution.get(rule_id, 0) + 1
            
            return {
                'period_days': days,
                'total_alerts': total_alerts,
                'active_alerts': active_alerts,
                'resolved_alerts': resolved_alerts,
                'acknowledged_alerts': acknowledged_alerts,
                'resolution_rate': resolved_alerts / total_alerts if total_alerts > 0 else 0,
                'severity_distribution': severity_distribution,
                'rule_distribution': rule_distribution
            }
            
        finally:
            db.close()
