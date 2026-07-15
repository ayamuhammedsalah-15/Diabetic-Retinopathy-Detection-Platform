-- MLOps Database Schema Extension
-- Extends existing Eye Disease Detection database with MLOps capabilities

-- Model Registry Table
CREATE TABLE IF NOT EXISTS model_registry (
    id SERIAL PRIMARY KEY,
    model_name VARCHAR(255) NOT NULL,
    model_version VARCHAR(50) NOT NULL,
    model_type VARCHAR(100) NOT NULL,
    framework VARCHAR(50) NOT NULL,
    file_path VARCHAR(500),
    file_size BIGINT,
    checksum VARCHAR(64),
    status VARCHAR(20) DEFAULT 'staging' CHECK (status IN ('staging', 'production', 'archived', 'deprecated')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    created_by VARCHAR(255),
    description TEXT,
    tags TEXT[],
    UNIQUE(model_name, model_version)
);

-- Model Training Metadata
CREATE TABLE IF NOT EXISTS model_training_metadata (
    id SERIAL PRIMARY KEY,
    model_registry_id INTEGER REFERENCES model_registry(id) ON DELETE CASCADE,
    training_run_id VARCHAR(100) UNIQUE NOT NULL,
    dataset_version VARCHAR(50),
    training_start_time TIMESTAMP,
    training_end_time TIMESTAMP,
    training_duration_seconds INTEGER,
    hyperparameters JSONB,
    training_config JSONB,
    environment_info JSONB,
    git_commit_hash VARCHAR(40),
    code_version VARCHAR(50)
);

-- Model Performance Metrics
CREATE TABLE IF NOT EXISTS model_performance_metrics (
    id SERIAL PRIMARY KEY,
    model_registry_id INTEGER REFERENCES model_registry(id) ON DELETE CASCADE,
    metric_type VARCHAR(50) NOT NULL,
    metric_name VARCHAR(100) NOT NULL,
    metric_value DECIMAL(10,6),
    metric_unit VARCHAR(20),
    dataset_split VARCHAR(20) CHECK (dataset_split IN ('train', 'validation', 'test')),
    recorded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    notes TEXT
);

-- Model Deployment History
CREATE TABLE IF NOT EXISTS model_deployment_history (
    id SERIAL PRIMARY KEY,
    model_registry_id INTEGER REFERENCES model_registry(id) ON DELETE CASCADE,
    deployment_environment VARCHAR(50) NOT NULL,
    deployment_status VARCHAR(20) CHECK (deployment_status IN ('pending', 'deployed', 'failed', 'rolled_back')),
    deployment_start_time TIMESTAMP,
    deployment_end_time TIMESTAMP,
    deployed_by VARCHAR(255),
    deployment_config JSONB,
    rollback_reason TEXT,
    UNIQUE(model_registry_id, deployment_environment, deployment_start_time)
);

-- Prediction Logs (Time Series Data)
CREATE TABLE IF NOT EXISTS prediction_logs (
    id BIGSERIAL PRIMARY KEY,
    prediction_id UUID DEFAULT gen_random_uuid() UNIQUE,
    model_registry_id INTEGER REFERENCES model_registry(id),
    image_id INTEGER REFERENCES retinal_image(image_id),
    patient_id INTEGER REFERENCES patient(patient_id),
    prediction_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    prediction_label VARCHAR(100) NOT NULL,
    confidence_score DECIMAL(5,4) CHECK (confidence_score >= 0 AND confidence_score <= 1),
    inference_latency_ms INTEGER,
    input_features JSONB,
    preprocessing_metadata JSONB,
    model_version VARCHAR(50),
    request_source VARCHAR(100),
    device_info JSONB,
    batch_prediction_id UUID,
    prediction_status VARCHAR(20) DEFAULT 'success' CHECK (prediction_status IN ('success', 'failed', 'timeout'))
);

-- Data Drift Detection
CREATE TABLE IF NOT EXISTS data_drift_metrics (
    id SERIAL PRIMARY KEY,
    model_registry_id INTEGER REFERENCES model_registry(id),
    detection_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    drift_type VARCHAR(50) NOT NULL,
    feature_name VARCHAR(100),
    drift_score DECIMAL(8,6),
    drift_threshold DECIMAL(8,6),
    is_drift_detected BOOLEAN DEFAULT FALSE,
    baseline_distribution JSONB,
    current_distribution JSONB,
    statistical_test VARCHAR(50),
    p_value DECIMAL(10,8),
    alert_sent BOOLEAN DEFAULT FALSE
);

-- Model Performance Monitoring
CREATE TABLE IF NOT EXISTS model_performance_monitoring (
    id BIGSERIAL PRIMARY KEY,
    model_registry_id INTEGER REFERENCES model_registry(id),
    monitoring_timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    time_window_minutes INTEGER DEFAULT 60,
    total_predictions INTEGER,
    successful_predictions INTEGER,
    failed_predictions INTEGER,
    average_confidence DECIMAL(5,4),
    average_latency_ms INTEGER,
    prediction_distribution JSONB,
    confidence_distribution JSONB,
    error_rate DECIMAL(5,4),
    throughput_predictions_per_minute DECIMAL(10,2)
);

-- Experiment Tracking
CREATE TABLE IF NOT EXISTS experiments (
    id SERIAL PRIMARY KEY,
    experiment_name VARCHAR(255) NOT NULL,
    experiment_id UUID DEFAULT gen_random_uuid() UNIQUE,
    project_name VARCHAR(255),
    start_time TIMESTAMP,
    end_time TIMESTAMP,
    status VARCHAR(20) DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed', 'cancelled')),
    created_by VARCHAR(255),
    description TEXT,
    tags TEXT[],
    parent_experiment_id UUID REFERENCES experiments(experiment_id),
    config JSONB
);

-- Experiment Runs
CREATE TABLE IF NOT EXISTS experiment_runs (
    id SERIAL PRIMARY KEY,
    experiment_id UUID REFERENCES experiments(experiment_id) ON DELETE CASCADE,
    run_id UUID DEFAULT gen_random_uuid() UNIQUE,
    run_name VARCHAR(255),
    start_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    end_time TIMESTAMP,
    status VARCHAR(20) DEFAULT 'running' CHECK (status IN ('running', 'completed', 'failed', 'scheduled')),
    artifact_uri VARCHAR(500),
    parameters JSONB,
    metrics JSONB,
    git_commit_hash VARCHAR(40),
    entry_point VARCHAR(255),
    source_version VARCHAR(50),
    docker_image VARCHAR(255)
);

-- Alert Configuration
CREATE TABLE IF NOT EXISTS alert_rules (
    id SERIAL PRIMARY KEY,
    rule_name VARCHAR(255) NOT NULL UNIQUE,
    rule_type VARCHAR(50) NOT NULL,
    metric_name VARCHAR(100),
    threshold_value DECIMAL(10,6),
    comparison_operator VARCHAR(10) CHECK (comparison_operator IN ('>', '<', '>=', '<=', '=', '!=')),
    time_window_minutes INTEGER,
    severity VARCHAR(20) CHECK (severity IN ('low', 'medium', 'high', 'critical')),
    is_active BOOLEAN DEFAULT TRUE,
    notification_channels TEXT[],
    cooldown_minutes INTEGER DEFAULT 60,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Alert History
CREATE TABLE IF NOT EXISTS alert_history (
    id BIGSERIAL PRIMARY KEY,
    alert_id UUID DEFAULT gen_random_uuid() UNIQUE,
    rule_id INTEGER REFERENCES alert_rules(id),
    triggered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved_at TIMESTAMP,
    severity VARCHAR(20),
    message TEXT,
    metric_value DECIMAL(10,6),
    threshold_value DECIMAL(10,6),
    status VARCHAR(20) DEFAULT 'active' CHECK (status IN ('active', 'resolved', 'acknowledged')),
    acknowledged_by VARCHAR(255),
    resolution_notes TEXT
);

-- Retraining Pipeline
CREATE TABLE IF NOT EXISTS retraining_jobs (
    id SERIAL PRIMARY KEY,
    job_id UUID DEFAULT gen_random_uuid() UNIQUE,
    trigger_type VARCHAR(50) CHECK (trigger_type IN ('scheduled', 'drift_detected', 'performance_degradation', 'manual')),
    trigger_reason TEXT,
    current_model_registry_id INTEGER REFERENCES model_registry(id),
    job_status VARCHAR(20) DEFAULT 'pending' CHECK (job_status IN ('pending', 'running', 'completed', 'failed', 'cancelled')),
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    training_config JSONB,
    evaluation_results JSONB,
    deployment_decision VARCHAR(20) CHECK (deployment_decision IN ('deploy', 'hold', 'reject')),
    deployment_reason TEXT,
    created_by VARCHAR(255),
    error_message TEXT
);

-- Create Indexes for Performance
CREATE INDEX IF NOT EXISTS idx_prediction_logs_timestamp ON prediction_logs(prediction_timestamp);
CREATE INDEX IF NOT EXISTS idx_prediction_logs_model_version ON prediction_logs(model_registry_id, prediction_timestamp);
CREATE INDEX IF NOT EXISTS idx_prediction_logs_patient ON prediction_logs(patient_id, prediction_timestamp);
CREATE INDEX IF NOT EXISTS idx_model_registry_status ON model_registry(status);
CREATE INDEX IF NOT EXISTS idx_model_performance_monitoring_timestamp ON model_performance_monitoring(monitoring_timestamp);
CREATE INDEX IF NOT EXISTS idx_data_drift_timestamp ON data_drift_metrics(detection_timestamp);
CREATE INDEX IF NOT EXISTS idx_alert_history_triggered ON alert_history(triggered_at);
CREATE INDEX IF NOT EXISTS idx_experiment_runs_status ON experiment_runs(status);

-- Create Partitioned Table for High-Volume Prediction Logs
CREATE TABLE IF NOT EXISTS prediction_logs_partitioned (
    LIKE prediction_logs INCLUDING ALL
) PARTITION BY RANGE (prediction_timestamp);

-- Create Monthly Partitions (example for current month)
-- These would be created dynamically based on current date
CREATE TABLE IF NOT EXISTS prediction_logs_y2024m01 PARTITION OF prediction_logs_partitioned
    FOR VALUES FROM ('2024-01-01') TO ('2024-02-01');

-- Create Views for Common Queries
CREATE OR REPLACE VIEW model_production_status AS
SELECT 
    mr.model_name,
    mr.model_version,
    mr.status,
    mr.created_at,
    mpm.metric_name,
    mpm.metric_value,
    mpm.dataset_split
FROM model_registry mr
LEFT JOIN model_performance_metrics mpm ON mr.id = mpm.model_registry_id
WHERE mr.status = 'production'
ORDER BY mr.created_at DESC;

CREATE OR REPLACE VIEW recent_predictions_summary AS
SELECT 
    DATE_TRUNC('hour', pl.prediction_timestamp) as hour,
    COUNT(*) as total_predictions,
    AVG(pl.confidence_score) as avg_confidence,
    AVG(pl.inference_latency_ms) as avg_latency,
    COUNT(*) FILTER (WHERE pl.prediction_status = 'failed') as failed_predictions
FROM prediction_logs pl
WHERE pl.prediction_timestamp >= NOW() - INTERVAL '24 hours'
GROUP BY DATE_TRUNC('hour', pl.prediction_timestamp)
ORDER BY hour DESC;

-- Triggers for Updated Timestamps
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = CURRENT_TIMESTAMP;
    RETURN NEW;
END;
$$ language 'plpgsql';

CREATE TRIGGER update_model_registry_updated_at 
    BEFORE UPDATE ON model_registry 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_alert_rules_updated_at 
    BEFORE UPDATE ON alert_rules 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
