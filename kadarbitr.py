import asyncio
from playwright.async_api import async_playwright
from bs4 import BeautifulSoup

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
        await page.locator("#sug-cases input[type='text']").press("Enter")
        await page.wait_for_timeout(500)

        print("Нажимаем 'Найти' и ждем обхода WASM...")
        
        case_link = None

        try:
            async with page.expect_response(
                lambda response: "/Kad/SearchInstances" in response.url and response.status == 200, 
                timeout=30000
            ) as response_info:
                
                await page.locator("button[alt='Найти']").click()

            response = await response_info.value
            html_response = await response.text()
            
            print(f"Успешно получено HTML карточек: {len(html_response)} байт")
            
            print("Извлекаем ссылку на карточку дела...")
            soup = BeautifulSoup(html_response, 'html.parser')
            
            a_tag = soup.find('a', class_='num_case')
            
            if a_tag and 'href' in a_tag.attrs:
                case_link = a_tag['href']
                print(f"✅ Найдена ссылка: {case_link}")
            else:
                print("❌ Ссылка не найдена. Возможно, дело не существует или изменилась верстка.")

        except Exception as e:
            print(f"Ошибка ожидания или парсинга: {e}")

        if case_link:
            print(f"\nПереходим в карточку дела: {case_link}")
            # переход в той же сессии - должно пустить без проблем.
            await page.goto(case_link)
            
            await page.wait_for_load_state("domcontentloaded")
            
            print("Карточка дела загружена.")
            
            from datetime import datetime
            
            card_html = await page.content()
            
            print("Парсим карточку дела...")
            soup = BeautifulSoup(card_html, 'html.parser')

            case_num_tag = soup.find('span', class_='js-case-header-case_num')
            case_num = case_num_tag.text.strip() if case_num_tag else "Номер не найден"

            chrono_blocks = soup.find_all('div', class_='b-chrono-cols')

            latest_date_obj = None
            latest_doc_name = "Документ не найден"
            latest_date_str = "Дата не найдена"

            for block in chrono_blocks:
                result_tag = block.find('h2', class_='b-case-result')
                date_tag = block.find('span', class_='b-reg-date')
                
                if not result_tag or not date_tag:
                    continue
                    
                # Ищем ссылку, но если ее нет - берем текст из h2
                link_tag = result_tag.find('a')
                doc_name_tag = link_tag if link_tag else result_tag
                doc_name = doc_name_tag.text.strip()
                
                date_str = date_tag.text.strip()
                
                try:
                    current_date_obj = datetime.strptime(date_str, "%d.%m.%Y")
                    
                    if latest_date_obj is None or current_date_obj > latest_date_obj:
                        latest_date_obj = current_date_obj
                        latest_date_str = date_str
                        latest_doc_name = doc_name
                except ValueError:
                    continue

            parsed_data = {
                0: {case_num: [latest_date_str, latest_doc_name]}
            }

            print("\nИтоговый результат:")
            print(parsed_data)

if __name__ == "__main__":
    asyncio.run(main())