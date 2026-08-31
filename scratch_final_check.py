import httpx

BASE = "http://127.0.0.1:8000"
with httpx.Client(timeout=30) as client:
    thread = client.post(f"{BASE}/threads", json={"title": "final check"}).json()
    msg = client.post(f"{BASE}/threads/{thread['id']}/messages",
                       json={"message": "LOT ABC123 7월 수율 왜 떨어졌어?"}).json()
    print(msg["answer"][:200])
    print("...")
    print("status:", msg["status"])
