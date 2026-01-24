from pathlib import Path
import os
import re
import requests
from playwright.sync_api import sync_playwright


BASE = os.getenv("BASE_URL", "http://127.0.0.1:5000")


HERE = Path(__file__).resolve().parent
OUT = HERE / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def slug(s: str) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def latest_job_id():
    r = requests.get(f"{BASE}/api/jobs", timeout=10)
    r.raise_for_status()
    jobs = r.json().get("jobs", [])
    if not jobs:
        return None
    jobs_sorted = sorted(jobs, key=lambda j: int(j.get("job_id", "0")), reverse=True)
    return jobs_sorted[0].get("job_id")


def show_only_section(page, section_id: str):
    page.evaluate(
        """(targetId) => {
            const sections = Array.from(document.querySelectorAll('main > div[id$="Section"]'));
            sections.forEach(el => el.classList.add('hidden'));
            const target = document.getElementById(targetId);
            if (target) target.classList.remove('hidden');
        }""",
        section_id,
    )


def set_upload_mode(page, mode: str):
    # mode: "full" or "quick"
    page.evaluate(
        """(mode) => {
            const full = document.getElementById('fullProcessMode');
            const quick = document.getElementById('quickUploadMode');
            const tabFull = document.getElementById('tabFullProcess');
            const tabQuick = document.getElementById('tabQuickUpload');

            if (!full || !quick) return;

            if (mode === 'quick') {
                full.classList.add('hidden');
                quick.classList.remove('hidden');
                if (tabFull && tabQuick) {
                    tabFull.classList.remove('border-blue-600','text-blue-600');
                    tabFull.classList.add('border-transparent','text-gray-500');
                    tabQuick.classList.remove('border-transparent','text-gray-500');
                    tabQuick.classList.add('border-blue-600','text-blue-600');
                }
            } else {
                quick.classList.add('hidden');
                full.classList.remove('hidden');
                if (tabFull && tabQuick) {
                    tabQuick.classList.remove('border-blue-600','text-blue-600');
                    tabQuick.classList.add('border-transparent','text-gray-500');
                    tabFull.classList.remove('border-transparent','text-gray-500');
                    tabFull.classList.add('border-blue-600','text-blue-600');
                }
            }
        }""",
        mode,
    )


with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1600, "height": 900})


    # 1) INDEX: captura automaticamente todas as "*Section"
    page.goto(BASE + "/", wait_until="load")
    page.wait_for_selector("#uploadSection", timeout=30000)

    section_ids = page.evaluate(
        """() => Array.from(document.querySelectorAll('main > div[id$="Section"]'))
              .map(el => el.id)"""
    )

    section_ids = list(section_ids)

    shot_index = 1

    for sid in section_ids:
        show_only_section(page, sid)

        # IMPORTANTE: esperar o fade-in/transition terminar antes do screenshot
        page.wait_for_timeout(800)  # ms [web:273]

        if sid == "uploadSection":
            # Variante 1: aba "Processamento Completo"
            set_upload_mode(page, "full")
            page.wait_for_selector("#fullProcessMode", timeout=30000)
            page.wait_for_timeout(800)  # ms [web:273]
            path = OUT / f"{shot_index:02d}_{slug(sid)}_full.png"
            page.screenshot(path=str(path), full_page=True)
            shot_index += 1

            # Variante 2: aba "Upload Rápido"
            set_upload_mode(page, "quick")
            page.wait_for_selector("#quickUploadMode", timeout=30000)
            page.wait_for_timeout(800)  # ms [web:273]
            path = OUT / f"{shot_index:02d}_{slug(sid)}_quick.png"
            page.screenshot(path=str(path), full_page=True)
            shot_index += 1

        else:
            path = OUT / f"{shot_index:02d}_{slug(sid)}.png"
            page.screenshot(path=str(path), full_page=True)
            shot_index += 1


    # 2) DASHBOARD (se houver job)
    job_id = os.getenv("JOB_ID") or latest_job_id()
    if job_id:
        dash_url = f"{BASE}/dashboard?job_id={job_id}"
        page.goto(dash_url, wait_until="load")
        page.wait_for_selector("#dashboardMain", timeout=30000)
        page.wait_for_timeout(800)  # ms [web:273]
        path = OUT / f"{shot_index:02d}_dashboard.png"
        page.screenshot(path=str(path), full_page=True)


    browser.close()


print("Saved screenshots to:", OUT)
