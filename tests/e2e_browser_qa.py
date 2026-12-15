"""
Automated Live Browser UI Walkthrough & Visual QA using Chrome + Selenium.

Tests https://feasibility-assignment.onrender.com/ (or TARGET_URL env var):
  - Cold-start load & Groq status check
  - IGR & RERA Data modal & Architecture & Logic modal
  - Full 6-step Guided Flow (Bandra Redevelopment)
  - Section 6 KPIs, SVG Cash-Flow Chart, Q0-QN Schedule, 5x5 Sensitivity Switcher, IC Memo
  - Instant Quick-Analysis Mode (Thane JV Greenfield)
  - Desktop (1440x900) & Mobile (390x844) horizontal overflow & visual screenshot capture
  - Browser console error inspection
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

TARGET_URL = os.getenv("TARGET_URL", "https://feasibility-assignment.onrender.com/").strip()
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
    opts.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    return webdriver.Chrome(options=opts)


def wait_click(driver: webdriver.Chrome, by: By, sel: str, timeout: int = 20) -> None:
    el = WebDriverWait(driver, timeout).until(EC.element_to_be_clickable((by, sel)))
    driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", el)
    time.sleep(0.15)
    el.click()


def check_no_overflow(driver: webdriver.Chrome, label: str) -> None:
    overflow = driver.execute_script(
        "return document.documentElement.scrollWidth - window.innerWidth;"
    )
    print(f"[LAYOUT] {label}: horizontal overflow = {overflow}px")
    assert overflow <= 2, f"Horizontal overflow detected on {label}: {overflow}px"


def main() -> int:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    driver = make_driver()
    wait = WebDriverWait(driver, 75)  # allow Render free-tier cold start

    try:
        print(f"Opening {TARGET_URL} ...")
        t0 = time.time()
        driver.get(TARGET_URL)

        # Wait for initial market context & Section 1 evaluation to populate
        wait.until(
            lambda d: d.find_element(By.ID, "igrPrimaryMed").text.strip() not in ("", "—")
            and d.find_element(By.ID, "cpMaxFsi").text.strip() not in ("", "—")
        )
        load_sec = time.time() - t0
        groq_status = driver.find_element(By.ID, "groqStatusText").text.strip()
        igr_med = driver.find_element(By.ID, "igrPrimaryMed").text.strip()
        max_fsi = driver.find_element(By.ID, "cpMaxFsi").text.strip()
        print(f"[LOAD] Loaded in {load_sec:.1f}s | Groq Pill: '{groq_status}' | Bandra Primary Med: {igr_med} | Max FSI: {max_fsi}")

        check_no_overflow(driver, "Step 1 Desktop")
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa_step1_desktop.png"))

        # 1. Inspect Data Explorer Modal
        wait_click(driver, By.ID, "btnOpenExplorer")
        wait.until(
            lambda d: len(d.find_elements(By.CSS_SELECTOR, "#explorerTbody tr")) > 0
        )
        igr_count = driver.find_element(By.ID, "explorerCountBadge").text.strip()
        wait_click(driver, By.ID, "tabReraData")
        wait.until(
            lambda d: "projects" in d.find_element(By.ID, "explorerCountBadge").text
        )
        rera_count = driver.find_element(By.ID, "explorerCountBadge").text.strip()
        print(f"[MODAL] Data Explorer OK -> IGR: '{igr_count}' | RERA: '{rera_count}'")
        wait_click(driver, By.ID, "btnCloseExplorer")

        # 2. Inspect Architecture & Logic Modal
        wait_click(driver, By.ID, "btnOpenMethodology")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "methodologyModal").get_attribute("class")
        )
        print("[MODAL] Architecture & Logic modal opened cleanly.")
        wait_click(driver, By.ID, "btnCloseMethodology")

        # 3. Walk Steps 1 -> 2 -> 3 -> 4 -> 5 -> 6 (Default Bandra Redevelopment)
        wait_click(driver, By.ID, "btnLockSection1")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section2View").get_attribute("class")
            and d.find_element(By.ID, "wfNetSaleBua").text.strip() not in ("", "—")
        )
        print("[STEP 2] Net Sale BUA:", driver.find_element(By.ID, "wfNetSaleBua").text.strip())
        check_no_overflow(driver, "Step 2 Desktop")

        wait_click(driver, By.ID, "btnLockSection2")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section3View").get_attribute("class")
            and d.find_element(By.ID, "msTotalUnits").text.strip() not in ("", "—")
        )
        print(
            "[STEP 3] Total Units:",
            driver.find_element(By.ID, "msTotalUnits").text.strip(),
            "| Dev Carpet:",
            driver.find_element(By.ID, "asNetDevCarpet").text.strip(),
        )
        check_no_overflow(driver, "Step 3 Desktop")

        wait_click(driver, By.ID, "btnLockSection3")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section4View").get_attribute("class")
            and d.find_element(By.ID, "cbTotalCost").text.strip() not in ("", "—")
        )
        print(
            "[STEP 4] Total Pre-Finance Cost:",
            driver.find_element(By.ID, "cbTotalCost").text.strip(),
            "| Q0 Cash:",
            driver.find_element(By.ID, "q0TotalCash").text.strip(),
        )
        check_no_overflow(driver, "Step 4 Desktop")

        wait_click(driver, By.ID, "btnLockSection4")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section5View").get_attribute("class")
            and d.find_element(By.ID, "s5ProjIrr").text.strip() not in ("", "—")
        )
        print(
            "[STEP 5] Project IRR:",
            driver.find_element(By.ID, "s5ProjIrr").text.strip(),
            "| Equity IRR:",
            driver.find_element(By.ID, "s5EqIrr").text.strip(),
            "| NPV:",
            driver.find_element(By.ID, "s5Npv").text.strip(),
        )
        check_no_overflow(driver, "Step 5 Desktop")

        wait_click(driver, By.ID, "btnLockSection5")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section6View").get_attribute("class")
            and d.find_element(By.ID, "kpiNetMargin").text.strip() not in ("", "—")
        )
        print(
            "[STEP 6 - Bandra Redev] Net Margin:",
            driver.find_element(By.ID, "kpiNetMargin").text.strip(),
            "| Proj IRR:",
            driver.find_element(By.ID, "kpiProjIrr").text.strip(),
            "| Eq IRR:",
            driver.find_element(By.ID, "kpiEqIrr").text.strip(),
            "| NPV:",
            driver.find_element(By.ID, "kpiNpv").text.strip(),
            "| Peak Eq:",
            driver.find_element(By.ID, "kpiPeakEq").text.strip(),
        )

        # Verify SVG cash-flow chart rendered
        svg_rects = len(driver.find_elements(By.CSS_SELECTOR, "#s6CashFlowChart svg rect"))
        assert svg_rects >= 10, f"Expected >=10 cash flow bars in SVG chart, got {svg_rects}"

        # Toggle Q0-QN Schedule
        wait_click(driver, By.ID, "btnToggleSchedule")
        sched_rows = len(driver.find_elements(By.CSS_SELECTOR, "#s6ScheduleTbody tr"))
        assert sched_rows >= 10, f"Expected >=10 schedule rows, got {sched_rows}"
        print(f"[STEP 6] SVG Bars: {svg_rects} | Schedule Rows: {sched_rows}")

        # Test Sensitivity Metric Switcher
        wait_click(driver, By.CSS_SELECTOR, '[data-metric="net_margin_pct"]')
        time.sleep(0.15)
        wait_click(driver, By.CSS_SELECTOR, '[data-metric="project_npv_cr"]')
        time.sleep(0.15)
        wait_click(driver, By.CSS_SELECTOR, '[data-metric="equity_irr_pct"]')

        # Verify Redevelopment stress tables
        stress_text = driver.find_element(By.ID, "s6StressBody").text
        assert "Extra Free Area % Stress" in stress_text and "Transit-Rent Delay Stress" in stress_text

        # Generate IC Memo via Groq
        wait_click(driver, By.ID, "btnRunIcMemo")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "s6IcVerdict").get_attribute("class")
        )
        verdict = driver.find_element(By.ID, "s6IcVerdict").text.strip()
        memo_text = driver.find_element(By.ID, "s6IcMemoBody").text.strip().splitlines()[-1]
        print(f"[STEP 6 IC MEMO] Verdict: {verdict} | {memo_text}")

        check_no_overflow(driver, "Step 6 Desktop")
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa_step6_redev_top.png"))
        driver.execute_script("window.scrollTo(0, 750);")
        time.sleep(0.2)
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa_step6_redev_mid.png"))

        # 4. Test Instant Quick-Analysis Mode (Thane 6,500 sqm JV)
        driver.execute_script("window.scrollTo(0, 0);")
        wait_click(driver, By.ID, "stepBtn1")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section1View").get_attribute("class")
        )
        wait_click(
            driver,
            By.CSS_SELECTOR,
            '[data-prompt*="Pokhran Road Thane West"]',
        )
        wait_click(driver, By.ID, "btnQuickAnalyze")
        wait.until(
            lambda d: "hidden" not in d.find_element(By.ID, "section6View").get_attribute("class")
            and "Thane" in d.find_element(By.ID, "s6SubLine").text
        )
        print(
            "[QUICK-ANALYZE - Thane JV]",
            driver.find_element(By.ID, "s6SubLine").text.strip(),
            "| Eq IRR:",
            driver.find_element(By.ID, "kpiEqIrr").text.strip(),
        )
        gf_stress = driver.find_element(By.ID, "s6StressBody").text
        assert "Outright Purchase" in gf_stress and "JV Revenue Share" in gf_stress
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa_step6_quick_thane.png"))

        # 5. Mobile Responsive Viewport Check (390x844)
        driver.set_window_size(390, 844)
        time.sleep(0.4)
        check_no_overflow(driver, "Step 6 Mobile 390px")
        driver.save_screenshot(str(SCREENSHOT_DIR / "qa_step6_mobile.png"))

        # 6. Browser Console Error Audit
        logs = driver.get_log("browser")
        severe = [l for l in logs if l.get("level") == "SEVERE"]
        print(f"[CONSOLE] Total logs: {len(logs)} | SEVERE errors: {len(severe)}")
        for l in severe:
            print("  SEVERE:", l.get("message"))
        assert len(severe) == 0, f"Found {len(severe)} SEVERE browser console errors!"

        print("\nALL LIVE BROWSER UI & VISUAL QA CHECKS PASSED!")
        return 0
    finally:
        driver.quit()


if __name__ == "__main__":
    sys.exit(main())
