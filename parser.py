import asyncio
import logging
import random
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)

class ParserTemplate:
    def _get_random_user_agent(self) -> str:
        """
        Возвращает случайный User-Agent (заглушка).
        
        :return: Строка с User-Agent.
        """
        user_agents: list[str] = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.1.2 Safari/605.1.15",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36 Edg/146.0.0.0"
        ]
        return random.choice(user_agents)

    def _get_random_proxy(self) -> dict[str, str] | None:
        """
        Возвращает настройки прокси (заглушка).
        
        :return: Словарь с настройками прокси или None.
        """
        return None


class KadArbitrParser(ParserTemplate):
    """
    Парсер для сайта Картотеки арбитражных дел (kad.arbitr.ru).

    Обоснование выбора технологий:
    - Playwright: Сайт использует антибот-защиту (требует решения JS-задач, 
      скачивания wasm-файлов, проверяет специфичные заголовки браузера). 
      Обойти это с помощью обычных HTTP-запросов (например, requests) невозможно или крайне сложно.
    - BeautifulSoup (bs4): Используется для парсинга HTML, так как 
      итоговый ответ с данными дела от сервера приходит в виде HTML-разметки.
    """

    def __init__(self, browser: Browser):
        """
        Инициализация парсера.
        
        :param browser: Ядро браузера Playwright для создания изолированных контекстов.
        """
        self.browser = browser

    async def _create_context(self) -> BrowserContext:
        """
        Создает изолированный контекст браузера со своим UA и прокси.
        
        :return: Объект BrowserContext.
        """
        ua = self._get_random_user_agent()
        proxy = self._get_random_proxy()
        
        context_kwargs: dict[str, Any] = {
            "user_agent": ua,
            "viewport": {"width": 1920, "height": 1080}
        }
        
        if proxy:
            context_kwargs["proxy"] = proxy
            
        context = await self.browser.new_context(**context_kwargs)
        return context

    async def get_case_data(self, case_number: str, retries: int = 3, base_delay: float = 2.0) -> dict[str, Any]:
        """
        Цикл получения данных по делу.
        Оснащен механизмом повторных попыток с экспоненциальной задержкой.
        
        :param case_number: Номер арбитражного дела (напр. "А32-28873/2024").
        :param retries: Количество попыток при сетевых сбоях.
        :param base_delay: Базовое время ожидания между попытками в секундах.
        :return: Словарь с результатом.
        """
        for attempt in range(1, retries + 1):
            context: BrowserContext | None = None
            try:
                logging.info(f"[Kad] Старт обработки дела {case_number} (Попытка {attempt}/{retries})")
                
                context = await self._create_context()
                page = await context.new_page()
                
                await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                
                case_link = await self._search_case(page, case_number)
                if not case_link:
                    logging.warning(f"[Kad] Ссылка на дело {case_number} не найдена в интерфейсе.")
                    return {case_number: ["Ошибка", "Дело не найдено"]}
                
                result_data = await self._parse_card(page, case_link, case_number)
                
                logging.info(f"[Kad] Успешно завершена обработка дела {case_number}")
                return result_data

            except Exception as e:
                logging.warning(f"[Kad] Сбой при обработке дела {case_number}: {e}")
                
                if attempt < retries:
                    sleep_time = base_delay * (2 ** (attempt - 1))
                    logging.info(f"[Kad] Ожидание {sleep_time} сек. перед следующей попыткой...")
                    await asyncio.sleep(sleep_time)
                else:
                    logging.error(f"[Kad] Исчерпаны все {retries} попыток для дела {case_number}")
                    return {case_number: ["Ошибка", "Сетевой сбой / Таймаут"]}
            finally:
                if context:
                    await context.close()

    async def _search_case(self, page: Page, case_number: str) -> str | None:
        """
        Вводит номер дела в поиск и дожидается появления ссылки.
        
        :param page: Текущая страница.
        :param case_number: Номер дела.
        :return: Относительная или абсолютная ссылка на дело (href) или None.
        """
        await page.goto("https://kad.arbitr.ru/", wait_until="domcontentloaded")
        
        input_loc = page.locator("#sug-cases input[type='text']")
        await input_loc.fill(case_number)
        await input_loc.press("Enter")
        
        await page.wait_for_selector("#b-form-submit:not(.b-form-submit_noactive)", timeout=10000)
        await page.locator("button[alt='Найти']").click()

        link_locator = page.locator("a.num_case").first
        await link_locator.wait_for(state="visible", timeout=10000)
        
        return await link_locator.get_attribute("href")

    async def _parse_card(self, page: Page, case_link: str, case_number: str) -> dict[str, Any]:
        """
        Переходит по ссылке дела и возвращает распарсенный результат.
        
        :param page: Текущая страница (с пробитыми куками).
        :param case_link: Ссылка на карточку.
        :param case_number: Идентификатор для формирования ответа.
        :return: Словарь с данными.
        """
        if case_link.startswith("/"):
            case_link = f"https://kad.arbitr.ru{case_link}"
            
        await page.goto(case_link, wait_until="domcontentloaded")
        
        await page.wait_for_selector(".b-chrono-cols", timeout=10000)
        
        card_html = await page.content()
        return self._parse_card_html(card_html, case_number)

    def _parse_card_html(self, html: str, case_number: str) -> dict[str, Any]:
        """
        Синхронный метод для разбора HTML структуры карточки.
        Оснащен защитой от падения при отсутствии или изменении конкретных тегов.
        
        :param html: Исходный код страницы.
        :param case_number: Номер дела для ключа словаря.
        :return: Словарь формата { "Номер": ["Дата", "Название"] }.
        """
        soup = BeautifulSoup(html, 'html.parser')
        chrono_blocks = soup.find_all('div', class_='b-chrono-cols')

        latest_date_obj: datetime | None = None
        latest_doc_name: str = "Документ не найден"
        latest_date_str: str = "Дата не найдена"

        if not chrono_blocks:
            logging.warning(f"[Kad] Блоки хронологии (.b-chrono-cols) отсутствуют в HTML")

        for block in chrono_blocks:
            try:
                result_tag = block.find('h2', class_='b-case-result')
                date_tag = block.find('span', class_='b-reg-date')
                
                if not result_tag or not date_tag:
                    continue
                    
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
                        
                except ValueError as ve:
                    logging.debug(f"Не удалось распарсить дату '{date_str}': {ve}")
                    continue
                    
            except Exception as e:
                logging.warning(f"Ошибка при разборе блока документа: {e}")
                continue

        return {case_number: [latest_date_str, latest_doc_name]}


async def main():
    async with async_playwright() as p:
        # Для Docker обязательно headless=True
        browser = await p.chromium.launch(headless=False)
        
        parser = KadArbitrParser(browser)
        
        case_num = "А32-28873/2024"
        result = await parser.get_case_data(case_num, retries=3)
        
        print("--- РЕЗУЛЬТАТ ---")
        print(result)
        
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())