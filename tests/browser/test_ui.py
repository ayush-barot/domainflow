import os
import sys
from pathlib import Path
import subprocess
from playwright.sync_api import sync_playwright, expect

BASE = os.environ.get("NEXORA_BASE_URL", "http://127.0.0.1:8080")
OUT = Path("screenshots")
PASSWORD = "browser-test-password-123"


def promote_admin(email: str) -> None:
    if os.environ.get("NEXORA_LOCAL_PROMOTE") == "1":
        promote_script = Path(__file__).resolve().parents[2] / "backend" / "promote_admin.py"
        subprocess.run([sys.executable, str(promote_script), email], check=True)
    else:
        subprocess.run(["docker", "compose", "exec", "-T", "api", "python", "promote_admin.py", email], check=True)


def test_browser_workflow():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(BASE)
        expect(page.get_by_role("heading", name="Your digital identity. Starts here.")).to_be_visible()
        page.screenshot(path=OUT / "landing.png", full_page=True, animations="disabled")
        page.locator("#domain").fill("browser-portfolio")
        expect(page.get_by_text("browser-portfolio is available in the local registry.", exact=False)).to_be_visible()
        page.get_by_role("button", name="Reserve name", exact=True).click()
        page.locator(".tabs").get_by_role("button", name="Create account").click()
        page.locator("#account-email").fill("browser@example.com")
        page.locator("#account-password").fill(PASSWORD)
        page.locator(".accountpanel form").get_by_role("button", name="Create account").click()
        expect(page.get_by_role("heading", name="Manage your domains")).to_be_visible()
        expect(page.get_by_role("heading", name="Platform administration")).to_have_count(0)
        expect(page.locator("#claim-name")).to_have_value("browser-portfolio")
        page.get_by_role("button", name="Reserve name").click()
        expect(page.locator(".domainrow").get_by_text("browser-portfolio", exact=True)).to_be_visible()
        page.locator("#workspace").screenshot(path=OUT / "workspace.png", animations="disabled")
        page.get_by_role("button", name="Manage DNS").click()
        page.locator("#save-kind").select_option("CNAME")
        page.locator("#save-value").fill("example.org")
        page.get_by_role("button", name="Validate record").click()
        expect(page.get_by_text("Preview only — not published")).to_be_visible()
        page.locator("#save-kind").select_option("A")
        page.locator("#save-value").fill("8.8.8.8")
        page.get_by_role("button", name="Save desired record").click()
        expect(page.locator(".recordgrid").get_by_text("8.8.8.8", exact=True)).to_be_visible()
        page.locator("#dns-manager").screenshot(path=OUT / "dns-manager.png", animations="disabled")
        page.get_by_role("button", name="Edit / restore").click()
        page.locator("#save-value").fill("1.1.1.1")
        page.get_by_role("button", name="Update record").click()
        expect(page.locator(".recordgrid").get_by_text("1.1.1.1", exact=True)).to_be_visible()
        page.locator(".recordgrid").get_by_role("button", name="Delete", exact=True).click()
        page.get_by_role("dialog").get_by_role("button", name="Confirm delete").click()
        expect(page.get_by_text("Deletion pending", exact=False)).to_be_visible()
        page.locator("#report-name").fill("browser-portfolio")
        page.locator("#report-reason").fill("Synthetic browser test report.")
        page.get_by_role("button", name="Submit report").click()
        expect(page.get_by_text("submitted for review.", exact=False)).to_be_visible()
        page.reload()
        expect(page.get_by_role("heading", name="Manage your domains")).to_be_visible()
        page.get_by_role("button", name="Sign out", exact=True).click()
        page.goto(BASE + "/admin")
        expect(page.get_by_role("heading", name="Administrator sign in")).to_be_visible()
        page.locator("#admin-email").fill("browser@example.com")
        page.locator("#admin-password").fill(PASSWORD)
        page.locator(".accountpanel").get_by_role("button", name="Sign in").click()
        expect(page.get_by_text("Administrator access required.")).to_be_visible()
        expect(page.get_by_role("heading", name="Platform administration")).to_have_count(0)
        promote_admin("browser@example.com")
        page.locator("#admin-password").fill(PASSWORD)
        page.locator(".accountpanel").get_by_role("button", name="Sign in").click()
        expect(page.get_by_role("heading", name="Platform administration")).to_be_visible()
        page.get_by_role("button", name="Review report").click()
        page.locator("#review-note").fill("Synthetic browser test review.")
        page.get_by_role("button", name="Record decision").click()
        expect(page.get_by_text("report.reviewed", exact=False)).to_be_visible()
        page.locator(".adminpanel").screenshot(path=OUT / "admin.png", animations="disabled")
        assert not errors, errors
        mobile = browser.new_page(viewport={"width":390,"height":844}, device_scale_factor=1, is_mobile=True, has_touch=True)
        mobile.goto(BASE)
        expect(mobile.get_by_role("heading", name="Your digital identity. Starts here.")).to_be_visible()
        mobile.get_by_role("button",name="Menu").click()
        expect(mobile.get_by_role("link",name="DNS Management")).to_be_visible()
        mobile.get_by_role("button",name="Toggle color theme").click()
        expect(mobile.locator("html")).to_have_attribute("data-theme","light")
        mobile.get_by_role("button",name="Toggle color theme").click()
        assert mobile.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        mobile.screenshot(path=OUT / "mobile.png", full_page=True, animations="disabled")
        browser.close()
