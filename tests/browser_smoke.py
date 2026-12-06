"""Exercise the authenticated UI on a disposable deployment with two profiles."""
import os

from playwright.sync_api import expect, sync_playwright


def main():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH", "/usr/bin/chromium"))
        try:
            page = browser.new_page()
            page.goto(os.getenv("TEST_ORIGIN", "http://localhost:3000"))
            page.get_by_label("Admin password").fill(os.environ["ADMIN_PASSWORD"])
            page.get_by_role("button", name="Sign in").click()
            expect(page.get_by_role("heading", name="Create a campaign")).to_be_visible()
            page.get_by_label("Business or channel").select_option("creator-example")
            expect(page.locator(".brand strong").get_by_text("Example Channel", exact=True)).to_be_visible()
            page.get_by_label("Language", exact=True).select_option("hi")
            page.locator('input[type="file"]').set_input_files({
                "name": "voice.txt", "mimeType": "text/plain", "buffer": "आज हम एक पीडीएफ बनाएँगे।".encode(),
            })
            expect(page.get_by_label("Narration script")).to_have_value("आज हम एक पीडीएफ बनाएँगे।")
            page.get_by_role("button", name="Editorial").click()
            page.get_by_label("Type", exact=True).select_option("community")
            page.get_by_label("Title", exact=True).fill("Browser review smoke test")
            page.get_by_label("Draft", exact=True).fill("Disclosure: I work on the tool. Here is a walkthrough.")
            page.get_by_role("button", name="Save for review").click()
            row = page.get_by_text("Browser review smoke test", exact=False).first
            row.click()
            page.get_by_role("button", name="Approve draft").first.click()
            expect(page.get_by_role("link", name="Export approved draft").first).to_be_visible()
            page.get_by_label("Business or channel").select_option("pdftool4u")
            expect(page.locator(".brand strong").get_by_text("PDFTool4U", exact=True)).to_be_visible()
            expect(page.get_by_text("Browser review smoke test", exact=False)).to_have_count(0)
            page.get_by_role("button", name="Research", exact=True).click()
            page.get_by_label("Website page").select_option("jpg-to-pdf")
            page.get_by_label("Language", exact=True).select_option("es")
            page.get_by_role("button", name="Audit page").click()
            expect(page.get_by_text("Page audit complete.")).to_be_visible(timeout=25000)
            print("Sign-in, profile switch, UTF-8 script import, review/export and live SEO audit passed")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
