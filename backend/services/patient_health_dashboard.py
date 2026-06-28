"""
PULSE — Patient Health Metrics Dashboard
Real-time aggregation of vital signs, medication adherence, and clinical outcomes.
Provides doctors with patient wellness overview and trend analysis.
"""
from typing import List, Dict, Optional
from datetime import datetime, timedelta
from enum import Enum
import statistics

class VitalSign(Enum):
    BLOOD_PRESSURE = "blood_pressure"
    HEART_RATE = "heart_rate"
    TEMPERATURE = "temperature"
    BLOOD_GLUCOSE = "blood_glucose"
    WEIGHT = "weight"
    OXYGEN_SATURATION = "oxygen_saturation"

class HealthMetricRange:
    """Clinical reference ranges for vital signs."""
    
    RANGES = {
        VitalSign.BLOOD_PRESSURE: {"normal": "120/80", "high": "140/90"},
        VitalSign.HEART_RATE: {"normal": (60, 100), "alert": (50, 120)},
        VitalSign.TEMPERATURE: {"normal": (36.5, 37.5), "alert": (38.5, 39.0)},
        VitalSign.BLOOD_GLUCOSE: {"fasting_normal": (70, 100), "alert": (126, 200)},
        VitalSign.OXYGEN_SATURATION: {"normal": (95, 100), "low": (92, 95)},
    }

class PatientHealthMetric:
    """Single health measurement with timestamp and clinical context."""
    
    def __init__(self, patient_id: str, vital_type: VitalSign, value: float, unit: str, recorded_at: datetime):
        self.patient_id = patient_id
        self.vital_type = vital_type
        self.value = value
        self.unit = unit
        self.recorded_at = recorded_at
        self.is_abnormal = self._check_abnormal()
    
    def _check_abnormal(self) -> bool:
        """Compare against clinical reference ranges."""
        ranges = HealthMetricRange.RANGES.get(self.vital_type)
        if not ranges:
            return False
        
        if self.vital_type == VitalSign.HEART_RATE:
            return not (ranges["normal"][0] <= self.value <= ranges["normal"][1])
        elif self.vital_type == VitalSign.TEMPERATURE:
            return not (ranges["normal"][0] <= self.value <= ranges["normal"][1])
        elif self.vital_type == VitalSign.OXYGEN_SATURATION:
            return self.value < 95
        
        return False

class PatientHealthDashboard:
    """
    Aggregated patient health metrics with:
    - Vital sign tracking
    - Trend analysis
    - Medication adherence monitoring
    - Risk stratification
    """
    
    def __init__(self, patient_id: str):
        self.patient_id = patient_id
        self.metrics: List[PatientHealthMetric] = []
        self.medication_log: Dict[str, List[dict]] = {}
        self.last_updated = datetime.now()
    
    def add_vital_sign(self, vital_type: VitalSign, value: float, unit: str) -> None:
        """Record new vital sign measurement."""
        metric = PatientHealthMetric(
            patient_id=self.patient_id,
            vital_type=vital_type,
            value=value,
            unit=unit,
            recorded_at=datetime.now()
        )
        self.metrics.append(metric)
        self.last_updated = datetime.now()
    
    def get_trend_analysis(self, vital_type: VitalSign, days: int = 30) -> Dict:
        """Analyze vital sign trends over specified period."""
        cutoff_date = datetime.now() - timedelta(days=days)
        recent_metrics = [
            m.value for m in self.metrics
            if m.vital_type == vital_type and m.recorded_at >= cutoff_date
        ]
        
        if not recent_metrics:
            return {"trend": "no_data", "measurements": 0}
        
        avg = statistics.mean(recent_metrics)
        stddev = statistics.stdev(recent_metrics) if len(recent_metrics) > 1 else 0
        
        # Determine trend direction
        if len(recent_metrics) >= 2:
            trend = "improving" if recent_metrics[-1] < recent_metrics[0] else "worsening"
        else:
            trend = "stable"
        
        return {
            "vital_type": vital_type.value,
            "trend": trend,
            "average": round(avg, 2),
            "std_dev": round(stddev, 2),
            "measurements": len(recent_metrics),
            "period_days": days,
            "latest_value": recent_metrics[-1] if recent_metrics else None,
            "abnormal_readings": sum(1 for m in self.metrics if m.is_abnormal and m.vital_type == vital_type)
        }
    
    def log_medication_taken(self, drug_name: str, dosage: str, time_taken: datetime) -> None:
        """Log patient medication adherence."""
        if drug_name not in self.medication_log:
            self.medication_log[drug_name] = []
        
        self.medication_log[drug_name].append({
            "dosage": dosage,
            "time_taken": time_taken.isoformat(),
            "adherent": True
        })
    
    def get_adherence_score(self, drug_name: str, expected_daily_doses: int = 1) -> float:
        """Calculate medication adherence percentage over last 30 days."""
        if drug_name not in self.medication_log:
            return 0.0
        
        cutoff_date = datetime.now() - timedelta(days=30)
        recent_doses = [
            d for d in self.medication_log[drug_name]
            if datetime.fromisoformat(d["time_taken"]) >= cutoff_date
        ]
        
        expected_doses = expected_daily_doses * 30
        actual_doses = len(recent_doses)
        
        return round((actual_doses / expected_doses * 100) if expected_doses > 0 else 0, 1)
    
    def get_risk_summary(self) -> Dict:
        """Generate patient health risk summary."""
        abnormal_count = sum(1 for m in self.metrics if m.is_abnormal)
        total_count = len(self.metrics)
        
        risk_level = "low"
        if abnormal_count > 0:
            abnormal_pct = (abnormal_count / total_count * 100) if total_count > 0 else 0
            if abnormal_pct > 50:
                risk_level = "critical"
            elif abnormal_pct > 25:
                risk_level = "high"
            elif abnormal_pct > 10:
                risk_level = "moderate"
        
        return {
            "patient_id": self.patient_id,
            "risk_level": risk_level,
            "abnormal_readings": abnormal_count,
            "total_readings": total_count,
            "last_updated": self.last_updated.isoformat(),
            "monitoring_status": "active"
        }

# Dashboard registry
patient_dashboards: Dict[str, PatientHealthDashboard] = {}

def get_or_create_dashboard(patient_id: str) -> PatientHealthDashboard:
    """Get existing or create new patient health dashboard."""
    if patient_id not in patient_dashboards:
        patient_dashboards[patient_id] = PatientHealthDashboard(patient_id)
    return patient_dashboards[patient_id]
