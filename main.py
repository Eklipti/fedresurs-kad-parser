import logging
import sys
import asyncio
from datetime import datetime
from pathlib import Path
from playwright.async_api import async_playwright

from parser.excel import extract_inns_from_excel
from parser.fedresurs_kadarbitr import FedresursParser, KadArbitrParser
from db.database import (
    insert_new_inns, 
    get_inns_by_status, 
    update_fedresurs_result, 
    update_kadarbitr_result
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    stream=sys.stdout
)

DATA_DIR = Path("/app/data")

def process_excel_files():
    """
    Извлекает уникальные ИНН из Excel-файлов и загружает их в БД.
    Ищет все файлы .xlsx в смонтированной директории.
    
    :return: None.
    """
    """Шаг 1: Извлекает ИНН из Excel и кладет в БД со статусом from_xlsx."""
    logging.info("[Main] Начинаем чтение Excel файлов...")
    if not DATA_DIR.exists():
        logging.error(f"[Main] Директория {DATA_DIR} не найдена.")
        return

    xlsx_files = list(DATA_DIR.glob("*.xlsx"))
    if not xlsx_files:
        logging.info(f"[Main] В директории {DATA_DIR} не найдено .xlsx файлов.")
        return

    all_inns = set()
    for file_path in xlsx_files:
        extracted = extract_inns_from_excel(file_path)
        all_inns.update(extracted)

    if all_inns:
        insert_new_inns(list(all_inns), status="from_xlsx")
    else:
        logging.warning("[Main] Нет валидных ИНН для загрузки.")

async def run_parsers_pipeline():
    """
    Ищет номер дела по ИНН в Федресурсе, затем по номеру дела ищет документы в КАД.
    Забирает ИНН со статусом 'from_xlsx', управляет контекстами Playwright 
    и распределяет статусы в зависимости от успешности поиска.
    
    :return: None.
    """
    inns_to_process = get_inns_by_status("from_xlsx")
    
    if not inns_to_process:
        logging.info("[Main] Нет новых ИНН для парсинга (статус from_xlsx).")
        return

    logging.info(f"[Main] Найдено {len(inns_to_process)} ИНН для парсинга. Запускаем браузеры...")

    async with async_playwright() as p:
        api_context = await p.request.new_context()
        fed_parser = FedresursParser(api_context)
        
        browser = await p.chromium.launch(headless=False)
        kad_parser = KadArbitrParser(browser)

        for inn in inns_to_process:
            logging.info(f"[Main] Начало обработки ИНН: {inn}")
            
            fed_result = await fed_parser.get_data_by_inn(inn)
            
            if not fed_result:
                update_fedresurs_result(inn, status="fed_not_found")
                continue
                
            case_number, fed_date_str = fed_result
            
            try:
                fed_date_obj = datetime.fromisoformat(fed_date_str).date()
                status = "fed_parsers_done"
            except Exception:
                status = "fed_parser_error"
                fed_date_obj = None

            update_fedresurs_result(inn, status, case_number, fed_date_obj)

            if status != "fed_parsers_done":
                continue

            kad_result = await kad_parser.get_case_data(case_number, retries=3)
            
            if kad_result[0] == "Ошибка":
                status = "kad_not_found" if kad_result[1] == "Дело не найдено" else "kad_parser_error"
                update_kadarbitr_result(inn, status)
                continue
                
            kad_date_str, kad_doc_name = kad_result
            
            try:
                kad_date_obj = datetime.strptime(kad_date_str, "%d.%m.%Y").date()
                status = "kad_parsers_done"
            except Exception:
                status = "kad_parser_error"
                kad_date_obj = None

            update_kadarbitr_result(inn, status, kad_date_obj, kad_doc_name)

        await api_context.dispose()
        await browser.close()

async def main():
    """
    Главный процесс-оркестратор парсера.
    
    :return: None.
    logging.info("[Main] Запуск конвейера...")
    """
    process_excel_files()
    
    await run_parsers_pipeline()
    
    logging.info("[Main] Конвейер успешно завершил работу.")

if __name__ == "__main__":
    asyncio.run(main())