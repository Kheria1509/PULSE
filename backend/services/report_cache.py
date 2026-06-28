"""
PULSE — Report Caching Layer
Optimized patient report retrieval with TTL-based in-memory cache.
Reduces database queries for frequently accessed patient reports.
"""
import json
import time
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

class ReportCache:
    """Simple in-memory cache for patient reports with 1-hour TTL."""
    
    def __init__(self, ttl_seconds: int = 3600):
        self.cache: Dict[str, Dict[str, Any]] = {}
        self.ttl = ttl_seconds
    
    def get(self, patient_id: str) -> Optional[Dict]:
        """Retrieve cached report if not expired."""
        if patient_id in self.cache:
            entry = self.cache[patient_id]
            if time.time() - entry["timestamp"] < self.ttl:
                return entry["data"]
            else:
                del self.cache[patient_id]
        return None
    
    def set(self, patient_id: str, report_data: Dict) -> None:
        """Cache patient report with timestamp."""
        self.cache[patient_id] = {
            "data": report_data,
            "timestamp": time.time()
        }
    
    def invalidate(self, patient_id: str) -> None:
        """Invalidate cache for a specific patient."""
        if patient_id in self.cache:
            del self.cache[patient_id]
    
    def clear_expired(self) -> None:
        """Remove all expired entries."""
        current_time = time.time()
        expired_keys = [
            k for k, v in self.cache.items()
            if current_time - v["timestamp"] >= self.ttl
        ]
        for key in expired_keys:
            del self.cache[key]

# Global cache instance
report_cache = ReportCache(ttl_seconds=3600)
