import asyncio
import sys
import logging
import random
from datetime import datetime
from typing import Any

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright, Browser, BrowserContext, Page, APIRequestContext, Error as PlaywrightError

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    stream=sys.stdout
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


class FedresursParser(ParserTemplate):
    """
    Парсер для API fedresurs.ru.
    Обоснование: Использует внутренний API-клиент Playwright для отправки легковесных GET-запросов 
    вместо эмуляции полноценного браузера, так как сервер отдает чистый JSON. requests или aiohttp
    не используется, т.к. Playwright будет использован повторно.
    """

    def __init__(self, api_context: APIRequestContext):
        """
        :param api_context: API-контекст Playwright для выполнения HTTP-запросов.
        """
        self.api_context = api_context

    async def get_data_by_inn(self, inn: str) -> dict[str, Any] | None:
        """
        Выполняет полный цикл получения данных по ИНН.
        
        :param inn: ИНН для поиска.
        :return: Список с номером дела и последней датой публикации, либо None при ошибке.
        """
        logging.info(f"[Fedresurs] Начинаем поиск по ИНН: {inn}")
        
        guid = await self._get_guid(inn)
        if not guid:
            logging.warning(f"[Fedresurs] Не удалось найти GUID для ИНН {inn}")
            return None
            
        logging.info(f"[Fedresurs] GUID найден. Получаем данные о банкротстве...")
        logging.debug(f"[Fedresurs] Полный GUID: {guid}")
        
        case_data = await self._get_bankruptcy_data(guid)
        if not case_data:
            logging.warning(f"[Fedresurs] Не удалось извлечь дело для GUID")
            return None
            
        return case_data

    async def _get_guid(self, inn: str) -> str | None:
        """
        Поиск внутреннего идентификатора (GUID) лица на портале.
        Осуществляет проверку на точное совпадение переданного ИНН 
        с результатами поисковой выдачи API.
        
        :param inn: ИНН физического или юридического лица (напр. "231138771115").
        :return: Строка с GUID (напр. "9050bfd8-7c05...") или None при отсутствии совпадений/ошибке.
        """
        url = f"https://fedresurs.ru/backend/persons?searchString={inn}&limit=15&offset=0&isActive=true"
        headers = {
            "User-Agent": self._get_random_user_agent(),
            "Referer": f"https://fedresurs.ru/entities?searchString={inn}",
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache"
        }
        
        try:
            response = await self.api_context.get(url, headers=headers, timeout=10000)
            if not response.ok:
                logging.error(f"[Fedresurs] Ошибка API при поиске ИНН. Статус: {response.status}")
                return None
                
            data = await response.json()
            page_data = data.get("pageData", [])
            
            if page_data:
                for person in page_data:
                    if person.get("inn") == inn:
                        return person.get("guid")
                logging.warning(f"[Fedresurs] Точного совпадения по ИНН {inn} не найдено.")
                return None
                
            return None
            
        except PlaywrightError as pe:
            logging.error(f"[Fedresurs] Ошибка сети Playwright при получении GUID: {pe}")
            return None
        except ValueError as ve:
            logging.error(f"[Fedresurs] Ошибка парсинга JSON при получении GUID: {ve}")
            return None

    async def _get_bankruptcy_data(self, guid: str) -> dict[str, Any] | None:
        """
        Получение данных по внутреннему идентификатору.
        Оснащен логикой поиска самого свежего дела на основе дат последних публикаций.
        
        :param guid: Внутренний идентификатор лица.
        :return: Список формата ["Номер дела", "Дата публикации"] (напр. ["А32-28873/2024", "2025-10-03T..."]) или None при отсутствии дел/ошибке.
        """
        url = f"https://fedresurs.ru/backend/persons/{guid}/bankruptcy"
        headers = {
            "User-Agent": self._get_random_user_agent(),
            "Referer": f"https://fedresurs.ru/persons/{guid}",
            "Accept": "application/json, text/plain, */*",
            "Cache-Control": "no-cache"
        }
        
        try:
            response = await self.api_context.get(url, headers=headers, timeout=10000)
            if not response.ok:
                logging.error(f"[Fedresurs] Ошибка API при получении дел. Статус: {response.status}")
                return None
                
            data = await response.json()
            legal_cases = data.get("legalCases", [])
            
            if not legal_cases:
                return None
                
            best_case = None
            global_latest_date_obj: datetime | None = None
            global_latest_date_str = "Дата не найдена"
            
            for case in legal_cases:
                for pub in case.get("lastPublications", []):
                    pub_date_str = pub.get("datePublish")
                    if pub_date_str:
                        try:
                            current_date_obj = datetime.fromisoformat(pub_date_str)
                            
                            if global_latest_date_obj is None or current_date_obj > global_latest_date_obj:
                                global_latest_date_obj = current_date_obj
                                global_latest_date_str = pub_date_str
                                best_case = case
                        except ValueError as ve:
                            logging.debug(f"[Fedresurs] Ошибка парсинга даты '{pub_date_str}': {ve}")
            
            if not best_case:
                logging.error(f"[Fedresurs] Не найдено ни одной корректной даты публикации для дел по GUID.")
                return None
                
            case_number = best_case.get("number")
            
            if not case_number:
                logging.error(f"[Fedresurs] У выбранного дела отсутствует номер.")
                return None
            
            return [case_number, global_latest_date_str]
            
        except PlaywrightError as pe:
            logging.error(f"[Fedresurs] Ошибка сети Playwright при получении данных дела: {pe}")
            return None
        except ValueError as ve:
            logging.error(f"[Fedresurs] Ошибка парсинга JSON при получении данных дела: {ve}")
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

    async def get_case_data(self, case_number: str, retries: int = 3, base_delay: float = 2.0) -> list[str]:
        """
        Цикл получения данных по делу.
        Оснащен механизмом повторных попыток с экспоненциальной задержкой.
        
        :param case_number: Номер арбитражного дела (напр. "А32-28873/2024").
        :param retries: Количество попыток при сетевых сбоях.
        :param base_delay: Базовое время ожидания между попытками в секундах.
        :return: Список формата ["Дата", "Название"] или ["Ошибка", "Причина"].
        """
        for attempt in range(1, retries + 1):
            context: BrowserContext | None = None
            try:
                logging.info(f"[Kad] Старт обработки дела {case_number} (Попытка {attempt}/{retries})")
                
                context = await self._create_context()
                page = await context.new_page()
                
                # kad блокирует запросы, когда navigator.webdriver имеет значение true
                await page.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                
                case_link = await self._search_case(page, case_number)
                if not case_link:
                    logging.warning(f"[Kad] Ссылка на дело {case_number} не найдена в интерфейсе.")
                    return ["Ошибка", "Дело не найдено"]
                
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
                    return ["Ошибка", "Сетевой сбой / Таймаут"]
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

    async def _parse_card(self, page: Page, case_link: str, case_number: str) -> list[str]:
        """
        Переходит по ссылке дела и возвращает распарсенный результат.
        
        :param page: Текущая страница (с пробитыми куками).
        :param case_link: Ссылка на карточку.
        :param case_number: Идентификатор для формирования ответа.
        :return: Список формата ["Дата", "Название"] или ["Ошибка", "Причина"].
        """
        if case_link.startswith("/"):
            case_link = f"https://kad.arbitr.ru{case_link}"
            
        await page.goto(case_link, wait_until="domcontentloaded")
        
        await page.wait_for_selector(".b-chrono-cols", timeout=10000)
        
        card_html = await page.content()
        return self._parse_card_html(card_html, case_number)

    def _parse_card_html(self, html: str, case_number: str) -> list[str]:
        """
        Синхронный метод для разбора HTML структуры карточки.
        Оснащен защитой от падения при отсутствии или изменении конкретных тегов.
        
        :param html: Исходный код страницы.
        :param case_number: Номер дела (не используется в возвращаемом значении).
        :return: Список формата ["Дата", "Название"].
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

        return [latest_date_str, latest_doc_name]


async def main():
    async with async_playwright() as p:
        
        api_context = await p.request.new_context()
        fed_parser = FedresursParser(api_context)
        
        # Использовать Xvfb
        browser = await p.chromium.launch(headless=False)
        kad_parser = KadArbitrParser(browser)
        
        target_inn = "231138771115".strip()
        
        fed_result = await fed_parser.get_data_by_inn(target_inn)
        
        if not fed_result:
            logging.warning(f"Данные на Федресурсе для ИНН {target_inn} не найдены. Пропускаем поиск в КАД.")
            db_record = [target_inn, None, None, None, None]
        else:
            case_number, fed_date = fed_result
            logging.info(f"Федресурс: ИНН={target_inn}, Дело={case_number}, Дата={fed_date}")
            
            kad_result = await kad_parser.get_case_data(case_number, retries=3)
            logging.info(f"КАД: {kad_result}")
            
            # Склеиваем списки: [ИНН] + [Дело, Дата Федресурс] + [Дата КАД, Документ КАД]
            db_record = [target_inn] + fed_result + kad_result
            
            logging.info(f"Готовая запись для БД: {db_record}")        

        await api_context.dispose()
        await browser.close()

if __name__ == "__main__":
    asyncio.run(main())