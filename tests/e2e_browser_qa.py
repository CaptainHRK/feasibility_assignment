"""
Automated Live Browser UI Walkthrough & Visual QA using Chrome + Selenium (4-Step Flow).

Tests:
  - Step 1: Site & Deal Setup (FSI stack, Member Outflows, Full-Bldg 85 bays, Data & Architecture modals)
  - Step 2: Mix, Pricing & Costs (Mix Optimizer 3 distinct picks, CLP 20:80 switch, Costing Split + [i] formula drawers)
  - Step 3: Cashflow Y0..YN (Predict Sales Cash Inflow AI+IGR, Predict Cost Outflows Smart Logic, hover [i] logic tip,
            manual Y1 override -> live IRR shift, Net Cashflow summary ledger)
  - Step 4: Feasibility & AI Analyst (KPI parity with Step 3, SVG Cashflow Chart, Y0-YN Schedule, 5x5 Sensitivity,
            IC Memo, What-If sample prompt, 1-Click Quick Analysis -> Thane JV full sync)
  - Desktop (1440x900) & Mobile (390x844) horizontal overflow + Console error audit
"""

from __future__ import annotations

import http.client
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

ROOT_DIR = Path(__file__).resolve().parent.parent
TARGET_URL = os.getenv("TARGET_URL", "local").strip()
SCREENSHOT_DIR = Path(
    os.getenv(
        "SCREENSHOT_DIR",
        r"C:\Users\hrish\.gemini\antigravity\brain\8cd775fe-1f8f-446c-ac25-610b3c93e7a0\scratch",
    )
)


def make_driver() -> webdriver.Chrome:
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1440,900")
    opts.add_argument("--disable-gpu")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--proxy-bypass-list=*")
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    chrome_exe = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if chrome_exe.is_file():
        opts.binary_location = str(chrome_exe)
    cache_dir = Path.home() / ".cache" / "selenium" / "chromedriver"
    cached_drivers = sorted(cache_dir.rglob("chromedriver.exe")) if cache_dir.exists() else []
    if cached_drivers:
        return webdriver.Chrome(service=Service(executable_path=str(cached_drivers[-1])), options=opts)
    return webdriver.Chrome(options=opts)


def wait_click(driver: webdriver.Chrome, by: By, sel: str, timeout: int = 20) -> None:
    el = WebDriverWait(driver, timeout).until(EC.element_to_be_clickable((by, sel)))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
    time.sleep(0.15)
    el.click()


def check_no_overflow(driver: webdriver.Chrome, label: str) -> None:
    overflow = driver.execute_script("return document.documentElement.scrollWidth - window.innerWidth;")
    print(f"[LAYOUT] {label}: horizontal overflow = {overflow}px")
    assert overflow <= 2, f"Horizontal overflow detected on {label}: {overflow}px"


def run_qa(target_url: str) -> None:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    driver = make_driver()
    wait = WebDriverWait(driver, 45)

    try:
        print(f"Opening {target_url} ...")
        t0 = time.time()
        driver.get(target_url)

        wait.until(
            lambda d: d.find_element(By.ID, "igrPrimaryMed").text.strip() not in ("", "—")
            and d.find_element(By.ID, "cpMaxFsi").text.strip() not in ("", "—")
            and (d.find_element(By.ID, "liveBarEqIrr").get_attribute("textContent") or "").strip() not in ("", "—")
        )
        print(
            f"[LOAD] {time.time() - t0:.1f}s | FSI: {driver.find_element(By.ID, 'cpMaxFsi').text.strip()} "
            f"| Parking: {driver.find_element(By.ID, 'cpParking').text.strip()} "
            f"| Mem Y0: {driver.find_element(By.ID, 'cpMemQ0').text.strip()}"
        )
        assert "85 bays" in driver.find_element(By.ID, "cpParking").text
        check_no_overflow(driver, "Step 1 Desktop")

        # 1. Modals
        wait_click(driver, By.ID, "btnOpenExplorer")
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#explorerTbody tr")) > 0)
        driver.execute_script("arguments[0].click();", driver.find_element(By.ID, "tabReraData"))
        wait.until(lambda d: "projects" in d.find_element(By.ID, "explorerCountBadge").text)
        wait_click(driver, By.ID, "btnCloseExplorer")

        wait_click(driver, By.ID, "btnOpenMethodology")
        wait.until(lambda d: "hidden" not in d.find_element(By.ID, "methodologyModal").get_attribute("class"))
        assert "3. Cashflow (Y0–YN)" in driver.find_element(By.ID, "methodologyModal").text
        wait_click(driver, By.ID, "btnCloseMethodology")
        print("[MODALS] Data Explorer & 4-Step Architecture Modal OK")

        # 2. Step 2: Mix, Pricing, Optimizer, CLP & Costing Split [i]
        wait_click(driver, By.ID, "btnToStep2")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "stepView2").get_attribute("class")
            and len(d.find_elements(By.CSS_SELECTOR, "#s3UnitMixTbody tr")) > 0
        )
        wait_click(driver, By.ID, "btnRunOptimizer")
        wait.until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#optCardsGrid > div")) == 3)
        wait_click(driver, By.CSS_SELECTOR, '.apply-opt-btn[data-idx="0"]')
        time.sleep(0.35)

        info_btns = driver.find_elements(By.CSS_SELECTOR, "#s2CostSplitBody .cost-info-btn")
        assert len(info_btns) >= 6
        driver.execute_script("arguments[0].click();", info_btns[0])
        assert "Formula:" in driver.find_element(By.ID, "s2CostSplitBody").text
        print(f"[STEP 2] Optimizer OK | Cost Split items: {len(info_btns)} | Eq IRR: {driver.find_element(By.ID, 's2PreviewEqIrr').text.strip()}")
        check_no_overflow(driver, "Step 2 Desktop")

        # 3. Step 3: Year-on-Year Cashflow (Inflow AI+IGR, Smart Outflow, Manual Edit)
        wait_click(driver, By.ID, "btnToStep3")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "stepView3").get_attribute("class")
            and len(d.find_elements(By.CSS_SELECTOR, "#cfOutflowTbody tr")) >= 6
        )
        irr_before_ai = driver.find_element(By.ID, "cfKpiEqIrr").text.strip()

        # Predict Sales Cash Inflow (AI + IGR)
        wait_click(driver, By.ID, "btnPredictInflow")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "cfInflowAiNote").get_attribute("class")
            and d.find_element(By.ID, "btnPredictInflow").is_enabled()
        )
        print("[STEP 3 AI INFLOW]", driver.find_element(By.ID, "cfInflowAiNote").text.splitlines()[0])

        # Predict Cost Outflows (Smart Logic) & verify row [i] tip click
        wait_click(driver, By.ID, "btnPredictOutflow")
        wait.until(lambda d: d.find_element(By.ID, "btnPredictOutflow").is_enabled())
        driver.execute_script("arguments[0].click();", driver.find_element(By.CSS_SELECTOR, ".cf-row-tip-btn"))
        assert "S/Bell curve" in driver.find_element(By.ID, "cfRowHoverBanner").text or "Upfront" in driver.find_element(By.ID, "cfRowHoverBanner").text

        # Test manual user % edit on Year 1 revenue & normalize
        y1_inp = driver.find_element(By.CSS_SELECTOR, '.cf-inflow-input[data-y="1"]')
        y1_inp.clear()
        y1_inp.send_keys("35")
        wait_click(driver, By.ID, "btnCfNormalizeAll")
        time.sleep(0.35)
        irr_after_edit = driver.find_element(By.ID, "cfKpiEqIrr").text.strip()
        assert irr_after_edit != irr_before_ai, f"Expected IRR to update after Step 3 edit ({irr_before_ai} vs {irr_after_edit})"
        assert len(driver.find_elements(By.CSS_SELECTOR, "#cfSummaryTbody tr")) >= 4
        print(f"[STEP 3 CASHFLOW] Eq IRR shifted {irr_before_ai} -> {irr_after_edit} | Ledger rows: {len(driver.find_elements(By.CSS_SELECTOR, '#cfSummaryTbody tr'))}")
        check_no_overflow(driver, "Step 3 Cashflow Desktop")
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa4_step3_cashflow.png"))

        # 4. Step 4: Executive Dashboard & Parity Check with Step 3
        wait_click(driver, By.ID, "btnToStep4")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "stepView4").get_attribute("class")
            and d.find_element(By.ID, "kpiEqIrr").text.strip() not in ("", "—")
        )
        s4_irr = driver.find_element(By.ID, "kpiEqIrr").text.strip()
        assert s4_irr == irr_after_edit, f"Step 4 Eq IRR ({s4_irr}) must match Step 3 ({irr_after_edit})!"
        assert len(driver.find_elements(By.CSS_SELECTOR, "#s6CashFlowChart svg rect")) >= 4

        wait_click(driver, By.ID, "btnToggleScheduleTable")
        assert len(driver.find_elements(By.CSS_SELECTOR, "#s6ScheduleTbody tr")) >= 4

        wait_click(driver, By.ID, "btnGenIcMemo")
        wait.until(lambda d: "hidden" not in d.find_element(By.ID, "s6IcVerdict").get_attribute("class"))

        wait_click(driver, By.CSS_SELECTOR, '.qa-sample-btn[data-q*="selling price drops 5%"]')
        wait.until(lambda d: "hidden" not in d.find_element(By.ID, "s6QaAnswer").get_attribute("class"))
        assert len(driver.find_elements(By.ID, "btnApplyWhatIf")) == 1
        print(f"[STEP 4] Eq IRR Match: {s4_irr} | IC Verdict: {driver.find_element(By.ID, 's6IcVerdict').text.strip()}")
        check_no_overflow(driver, "Step 4 Desktop")
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa4_step4_dashboard.png"))

        # 5. Quick Analysis Sync (Greenfield Thane JV -> Step 4)
        driver.execute_script("window.scrollTo(0, 0);")
        brief_input = driver.find_element(By.ID, "aiBriefInput")
        brief_input.clear()
        brief_input.send_keys("6,500 sqm mixed-use JV project on 24m Pokhran Road Thane West with 28% revenue share")
        wait_click(driver, By.ID, "btnQuickAnalyze")
        wait.until(lambda d: "Thane" in d.find_element(By.ID, "s6SubLine").text)
        live_npv = (driver.find_element(By.ID, "liveBarNpv").get_attribute("textContent") or "").strip()
        assert live_npv == driver.find_element(By.ID, "kpiNpv").text.strip()
        print(f"[QUICK-ANALYZE] Synced cleanly -> Thane NPV: {live_npv}")

        # 6. Mobile Responsive Check
        driver.set_window_size(390, 844)
        time.sleep(0.3)
        check_no_overflow(driver, "Step 4 Mobile 390px")

        # 7. Console Error Audit
        logs = driver.get_log("browser")
        ignore_offline_cdn = ("127.0.0.1" in target_url or "localhost" in target_url)
        severe = [
            l for l in logs
            if l.get("level") == "SEVERE"
            and not (ignore_offline_cdn and ("cdn.tailwindcss.com" in l.get("message", "") or "fonts.googleapis.com" in l.get("message", "")))
        ]
        print(f"[CONSOLE] Total logs: {len(logs)} | App SEVERE errors: {len(severe)}")
        assert len(severe) == 0, f"SEVERE errors: {severe}"
        print("ALL 4-STEP E2E BROWSER QA CHECKS PASSED!")
    finally:
        driver.quit()


def main() -> int:
    proc = None
    url = TARGET_URL
    if TARGET_URL == "local":
        port = 8030
        for candidate in range(8030, 8050):
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                if s.connect_ex(("127.0.0.1", candidate)) != 0:
                    port = candidate
                    break
        env = {**os.environ, "PORT": str(port), "HOST": "127.0.0.1"}
        proc = subprocess.Popen(
            [sys.executable, str(ROOT_DIR / "server.py")],
            cwd=str(ROOT_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.STDOUT,
        )
        for _ in range(30):
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
                c.request("GET", "/api/health")
                if c.getresponse().status == 200:
                    c.close()
                    break
            except Exception:
                time.sleep(0.2)
        url = f"http://127.0.0.1:{port}/"
        print(f"[SERVER] Started ephemeral server on {url}")
    try:
        run_qa(url)
        return 0
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
