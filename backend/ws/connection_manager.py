"""
PULSE — WebSocket Manager
Manages live doctor inbox connections.
Each connected doctor receives real-time patient dispatch notifications.
"""
import asyncio
from typing import Dict, Set
from fastapi import WebSocket


class DoctorConnectionManager:
    """
    Manages active WebSocket connections from doctor portal clients.
    Key design: When patient is accepted, broadcast expiry to ALL other doctors
    watching that patient so their inbox item disappears immediately.
    """

    def __init__(self):
        # doctor_id -> WebSocket
        self.active_connections: Dict[str, WebSocket] = {}
        # patient_id (visit_id) -> set of doctor_ids who received the request
        self.pending_requests: Dict[str, Set[str]] = {}

    async def connect(self, doctor_id: str, websocket: WebSocket):
        await websocket.accept()
        self.active_connections[doctor_id] = websocket
        print(f"[WS] Doctor {doctor_id} connected. Online: {list(self.active_connections.keys())}")

    def disconnect(self, doctor_id: str):
        self.active_connections.pop(doctor_id, None)
        print(f"[WS] Doctor {doctor_id} disconnected.")

    async def send_to_doctor(self, doctor_id: str, message: dict):
        """Send a JSON message to a specific doctor."""
        ws = self.active_connections.get(doctor_id)
        if ws:
            try:
                await ws.send_json(message)
            except Exception as e:
                print(f"[WS] Failed to send to {doctor_id}: {e}")
                self.disconnect(doctor_id)

    async def broadcast_patient_request(self, visit_id: str, all_eligible_doctor_ids: list[str], payload: dict):
        """
        Send a patient intake request to all currently connected doctors.
        Records ALL eligible doctors (including offline) in pending_requests so
        that when one accepts, expiry is broadcast to everyone who might see it.

        Offline doctors are covered by GET /doctor/inbox/pending on next login.
        """
        # Track ALL eligible doctors (online + offline) for expiry broadcast
        self.pending_requests[visit_id] = set(all_eligible_doctor_ids)

        sent_count = 0
        for did in all_eligible_doctor_ids:
            ws = self.active_connections.get(did)
            if ws:
                try:
                    await ws.send_json({
                        "type": "new_patient_request",
                        "visit_id": visit_id,
                        **payload
                    })
                    sent_count += 1
                except Exception as e:
                    print(f"[WS] Failed to send to {did}: {e}")
                    self.disconnect(did)
        print(f"[DISPATCH] Patient request {visit_id} sent to {sent_count}/{len(all_eligible_doctor_ids)} connected doctors: {[d for d in all_eligible_doctor_ids if d in self.active_connections]}")


    async def broadcast_expiry(self, visit_id: str, accepted_by: str):
        """
        When one doctor accepts, send expiry to all OTHER doctors who received this request.
        Their inbox item disappears immediately.
        """
        doctors_to_expire = self.pending_requests.get(visit_id, set()) - {accepted_by}
        for did in doctors_to_expire:
            await self.send_to_doctor(did, {
                "type": "patient_request_expired",
                "visit_id": visit_id,
                "reason": f"Accepted by another doctor"
            })
        self.pending_requests.pop(visit_id, None)
        print(f"[DISPATCH] Expiry sent for {visit_id}. Expired for: {list(doctors_to_expire)}")

    async def notify_consultation_update(self, doctor_id: str, session_id: str, transcript_chunk: str, speaker: str):
        """Stream a Whisper transcript chunk to the active consultation view."""
        await self.send_to_doctor(doctor_id, {
            "type": "transcript_chunk",
            "session_id": session_id,
            "speaker": speaker,
            "text": transcript_chunk
        })

    def get_online_doctors(self) -> list[str]:
        return list(self.active_connections.keys())


# Global singleton
manager = DoctorConnectionManager()
