import time


def _wait(client, run_id, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = client.get(f"/api/runs/{run_id}").json()
        if r["status"] in ("done", "error"):
            return r
        time.sleep(0.2)
    raise TimeoutError


def test_health_and_models(client):
    h = client.get("/api/health").json()
    assert h["ok"] and h["mock"]
    keys = [m["key"] for m in client.get("/api/models").json()["models"]]
    assert "mock" in keys and "mock_b" in keys


def test_upload_dedupe_and_reject(client, video_file):
    v1 = client.post("/api/videos", files={"file": ("a.mp4", video_file.read_bytes())}).json()
    v2 = client.post("/api/videos", files={"file": ("b.mp4", video_file.read_bytes())}).json()
    assert v1["id"] == v2["id"] and v1["has_file"]
    assert client.post("/api/videos", files={"file": ("x.txt", b"abc")}).status_code == 400
    assert client.post("/api/videos", files={"file": ("x.mp4", b"not a video")}).status_code == 422


def test_full_flow(client, video_file):
    v = client.post("/api/videos", files={"file": ("a.mp4", video_file.read_bytes())}).json()
    run = client.post("/api/runs", json={"video_id": v["id"], "model": "mock"}).json()
    run = _wait(client, run["id"])
    assert run["status"] == "done" and run["metrics"]["has_gt"] is False

    # dùng lại kết quả
    again = client.post("/api/runs", json={"video_id": v["id"], "model": "mock"}).json()
    assert again["reused"] and again["id"] == run["id"]

    # ground truth -> chỉ số
    assert client.put(f"/api/videos/{v['id']}/gt", json={"segments": [[9, 3]]}).status_code == 422
    client.put(f"/api/videos/{v['id']}/gt", json={"segments": [[8, 12]]})
    m = client.get(f"/api/runs/{run['id']}").json()["metrics"]
    assert m["has_gt"] and m["auc_c"] is not None
    a = client.get(f"/api/runs/{run['id']}/analysis?threshold=0.4&branch=a").json()
    assert a["threshold"] == 0.4 and "false_alarms" in a

    # xuất
    csv = client.get(f"/api/runs/{run['id']}/export.csv").text
    assert csv.lstrip("﻿").startswith("snippet,start_s") and "gt_fraction" in csv
    html = client.get(f"/api/runs/{run['id']}/report?print=1").text
    assert "Báo cáo phát hiện bất thường" in html and "window.print" in html
    dl = client.get(f"/api/runs/{run['id']}/report?download=1")
    assert "attachment" in dl.headers["content-disposition"] and "bar-top\"" not in dl.text

    # lịch sử + lọc
    runs = client.get("/api/runs?has_gt=true&sort=-auc").json()["runs"]
    assert any(r["id"] == run["id"] for r in runs)

    # so sánh
    c = client.post("/api/comparisons", json={"video_id": v["id"], "models": ["mock", "mock_b"]}).json()
    assert len(c["runs"]) == 2
    for r in c["runs"]:
        _wait(client, r["id"])
    assert client.get(f"/api/comparisons/{c['id']}").json()["runs"][1]["status"] == "done"

    # video phát được, hỗ trợ tua
    assert client.get(f"/api/videos/{v['id']}/file", headers={"Range": "bytes=0-99"}).status_code == 206

    # xoá
    assert client.delete(f"/api/videos/{v['id']}").json()["ok"]
    assert client.get(f"/api/runs/{run['id']}").status_code == 404


def test_paging(client):
    r = client.get("/api/runs", params={"limit": 1, "offset": 0}).json()
    assert {"runs", "total", "offset", "limit"} <= r.keys() and len(r["runs"]) <= 1
    v = client.get("/api/videos", params={"limit": 2, "offset": 1}).json()
    assert v["offset"] == 1 and len(v["videos"]) <= 2 and v["total"] >= len(v["videos"])


def test_pdf_roundtrip(client):
    runs = client.get("/api/runs").json()["runs"]
    if not runs:
        return
    rid = runs[0]["id"]
    assert client.post(f"/api/runs/{rid}/report.pdf", content=b"not a pdf").status_code == 400
    url = client.post(f"/api/runs/{rid}/report.pdf", content=b"%PDF-1.4 test").json()["url"]
    r = client.get(url)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "attachment" in r.headers["content-disposition"]
    assert client.get(url).status_code == 404


def test_comparison_exports(client, video_file):
    comps = client.get("/api/comparisons").json()["comparisons"]
    if not comps:
        vid = client.post("/api/videos", files={"file": ("c.mp4", video_file.read_bytes())}).json()["id"]
        client.put(f"/api/videos/{vid}/gt", json={"segments": [[8, 12]]})
        cid = client.post("/api/comparisons", json={"video_id": vid, "models": ["mock", "mock_b"]}).json()["id"]
        import time
        for _ in range(60):
            if all(r["status"] == "done" for r in client.get(f"/api/comparisons/{cid}").json()["runs"]):
                break
            time.sleep(0.5)
    else:
        cid = comps[0]["id"]
    h = client.get(f"/api/comparisons/{cid}/report?threshold=0.4&branch=a")
    assert h.status_code == 200 and "Báo cáo so sánh mô hình" in h.text
    c = client.get(f"/api/comparisons/{cid}/export.csv")
    assert c.status_code == 200 and "Chỉ số" in c.text and "attachment" in c.headers["content-disposition"]
    x = client.get(f"/api/comparisons/{cid}/export.xlsx")
    assert x.status_code == 200 and x.content[:2] == b"PK"
    u = client.post(f"/api/comparisons/{cid}/report.pdf", content=b"%PDF-1.4 x").json()["url"]
    assert client.get(u).status_code == 200
