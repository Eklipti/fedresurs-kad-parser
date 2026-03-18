import openpyxl
import logging
import zipfile
from pathlib import Path
from openpyxl.utils.exceptions import InvalidFileException

def extract_inns_from_excel(file_path: Path | str) -> list[str]:
    """
    Открывает первую страницу Excel-файла, находит столбец 'ИНН' на первой строке
    и извлекает все валидные ИНН (10 или 12 цифр).
    
    :param file_path: Путь к Excel-файлу.
    :return: Список извлеченных валидных ИНН (в виде строк).
    """
    file_path = Path(file_path)
    valid_inns = []

    if not file_path.exists():
        logging.error(f"[EXCEL] Файл не найден по пути: {file_path}.")
        return valid_inns

    if not file_path.is_file():
        logging.error(f"[EXCEL] Указанный путь не является файлом: {file_path}")
        return valid_inns

    try:
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        logging.info(f"[EXCEL] Файл {file_path.name} успешно открыт")

        sheet = wb.worksheets[0]
        
        inn_col_idx = None
        for cell in sheet[1]:
            if cell.value and str(cell.value).strip().upper() == "ИНН":
                inn_col_idx = cell.column
                break
        
        if not inn_col_idx:
            logging.error("[EXCEL] Столбец 'ИНН' не найден в первой строке.")
            wb.close()
            return valid_inns

        logging.debug(f"[EXCEL] Столбец 'ИНН' найден.")

        for row_idx, row in enumerate(sheet.iter_rows(min_row=2, min_col=inn_col_idx, max_col=inn_col_idx, values_only=True), start=2):
            cell_value = row[0]
            
            if cell_value is not None:
                if isinstance(cell_value, float):
                    inn_str = str(int(cell_value)).strip()
                else:
                    inn_str = str(cell_value).strip()

                if inn_str.isdigit() and len(inn_str) in (10, 12):
                    valid_inns.append(inn_str)
                else:
                    logging.warning(f"[EXCEL] Строка {row_idx}: Некорректный ИНН '{inn_str}'. Пропущено.")

        wb.close()
        logging.info(f"[EXCEL] Парсинг завершен. Успешно извлечено {len(valid_inns)} ИНН.")

    except (InvalidFileException, zipfile.BadZipFile):
        logging.error(f"[EXCEL] Некорректный формат файла или файл поврежден: {file_path}")
    except Exception as e:
        logging.error(f"[EXCEL] Непредвиденная ошибка при обработке файла: {e}")

    return valid_inns