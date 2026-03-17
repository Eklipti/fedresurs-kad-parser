import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False) 
        
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36 Edg/146.0.0.0"
        )
        page = await context.new_page()
        

        await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")

        print("Загружаем сайт...")
        await page.goto("https://kad.arbitr.ru/")

        print("Вводим номер дела...")
        await page.locator("#sug-cases input[type='text']").fill("А32-28873/2024")
        await page.locator("#sug-cases input[type='text']").press("Enter") # чтобы введенный текст превратился в тег
        await page.wait_for_timeout(500)

        print("Нажимаем 'Найти' и ждем обхода WASM...")
        
        try:
            async with page.expect_response(
                lambda response: "/Kad/SearchInstances" in response.url and response.status == 200, 
                timeout=30000
            ) as response_info:
                
                await page.locator("button[alt='Найти']").click()

            response = await response_info.value
            html_response = await response.text()
            
            print(f"Успешно получено HTML карточек: {len(html_response)} байт")
            
            with open("cards.html", "w", encoding="utf-8") as f:
                f.write(html_response)
                
            print("Ответ сохранен в cards.html")

        except Exception as e:
            print(f"Ошибка ожидания: {e}")

        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())