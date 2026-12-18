import os
import json
import threading

_firestore_client = None
_firestore_init_attempted = False
_firestore_lock = threading.Lock()
_COLLECTION_NAME = os.getenv("FIRESTORE_COLLECTION", "tw_stock_quant_state")


def is_cloud_run() -> bool:
    return bool(os.getenv("K_SERVICE") or os.getenv("USE_FIRESTORE", "").lower() in ("1", "true", "yes"))


def _get_client():
    global _firestore_client, _firestore_init_attempted
    if not is_cloud_run():
        return None
    if _firestore_init_attempted:
        return _firestore_client
    with _firestore_lock:
        if _firestore_init_attempted:
            return _firestore_client
        _firestore_init_attempted = True
        try:
            from google.cloud import firestore
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT") or os.getenv("GCLOUD_PROJECT") or "tw-stock-quant"
            _firestore_client = firestore.Client(project=project_id)
            print(f"[Firestore] Connected to project '{project_id}', collection '{_COLLECTION_NAME}'", flush=True)
        except Exception as e:
            print(f"[Firestore] Init failed, falling back to local disk: {e}", flush=True)
            _firestore_client = None
    return _firestore_client


def load_json_state(doc_id: str, local_path: str, default_value):
    """
    Load state from Firestore when running on Cloud Run.
    If the Firestore document does not exist yet, seed it from local_path (if present)
    or default_value so existing data migrates automatically on first deploy.
    When running locally, reads directly from local_path.
    """
    client = _get_client()
    if client is not None:
        try:
            doc = client.collection(_COLLECTION_NAME).document(doc_id).get()
            if doc.exists:
                payload = doc.to_dict() or {}
                if "json_data" in payload:
                    return json.loads(payload["json_data"])
                if "data" in payload:
                    return payload["data"]
        except Exception as e:
            print(f"[Firestore] Read failed for '{doc_id}': {e}", flush=True)

    # Read from local disk (also used to seed Firestore on first Cloud Run boot)
    data = default_value
    loaded_from_disk = False
    if local_path and os.path.exists(local_path):
        try:
            with open(local_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                loaded_from_disk = True
        except Exception as e:
            print(f"[LocalStore] Read failed for '{local_path}': {e}", flush=True)

    if client is not None and loaded_from_disk:
        save_json_state(doc_id, local_path, data, write_local=False)

    return data


def save_json_state(doc_id: str, local_path: str, data, write_local: bool = True) -> bool:
    """
    Save state to local disk (if write_local) and to Firestore when running on Cloud Run.
    Stores serialized JSON string under 'json_data' to avoid Firestore nested-array / key limitations.
    """
    ok = True
    if write_local and local_path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(local_path)), exist_ok=True)
            with open(local_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"[LocalStore] Write failed for '{local_path}': {e}", flush=True)
            ok = False

    client = _get_client()
    if client is not None:
        try:
            serialized = json.dumps(data, ensure_ascii=False)
            client.collection(_COLLECTION_NAME).document(doc_id).set({
                "json_data": serialized,
            })
        except Exception as e:
            print(f"[Firestore] Write failed for '{doc_id}': {e}", flush=True)
            ok = False
    return ok
