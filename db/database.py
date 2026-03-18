import os
import logging
from datetime import date
from sqlalchemy import create_engine, Column, Integer, String, Date, ForeignKey
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError

DB_USER = os.getenv("POSTGRES_USER", "postgres")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "password")
DB_HOST = os.getenv("POSTGRES_HOST", "db")
DB_PORT = os.getenv("POSTGRES_PORT", "5432")
DB_NAME = os.getenv("POSTGRES_DB", "postgres")

DATABASE_URL = f"postgresql+psycopg2://{DB_USER}:{DB_PASS}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class ParsingStatus(Base):
    __tablename__ = 'parsing_status'
    
    id = Column(Integer, primary_key=True)
    inn = Column(String(12), unique=True, nullable=False)
    status = Column(String, nullable=False)
    # Поле updated_at обновляется триггером БД

class SubjectsCaseNumbers(Base):
    __tablename__ = 'subjects_case_numbers'
    
    id = Column(Integer, primary_key=True)
    inn = Column(String(12), ForeignKey('parsing_status.inn', ondelete='CASCADE'), nullable=False)
    case_number = Column(String, nullable=False)
    publish_date = Column(Date, nullable=False)

class SubjectsReasonBankruptcy(Base):
    __tablename__ = 'subjects_reason_bankruptcy'
    
    id = Column(Integer, primary_key=True)
    inn = Column(String(12), ForeignKey('parsing_status.inn', ondelete='CASCADE'), nullable=False)
    last_document_date = Column(Date, nullable=False)
    last_document_name = Column(String, nullable=False)

def insert_new_inns(inns: list[str], status: str) -> None:
    """
    Добавляет новые ИНН в базу данных.
    Пропускает дубликаты.
    
    :param inns: Список строк с ИНН.
    :param status: Статус для новых записей ('from_xlsx').
    :return: None.
    """    
    if not inns:
        return

    with SessionLocal() as session:
        try:
            values = [{"inn": inn, "status": status} for inn in inns]
            stmt = insert(ParsingStatus).values(values).on_conflict_do_nothing(index_elements=['inn'])
            session.execute(stmt)
            session.commit()
            logging.info(f"[DB] Успешно обработано {len(inns)} записей (статус '{status}').")
        except SQLAlchemyError as e:
            session.rollback()
            logging.error(f"[DB] Ошибка при сохранении новых ИНН: {e}")

def get_inns_by_status(target_status: str) -> list[str]:
    """
    Получает список ИНН из БД по указанному статусу.
    
    :param target_status: Строка статуса для фильтрации.
    :return: Список строк с ИНН, ожидающих обработки.
    """    
    with SessionLocal() as session:
        return [row[0] for row in session.query(ParsingStatus.inn).filter(ParsingStatus.status == target_status).all()]

def update_fedresurs_result(inn: str, status: str, case_number: str = None, publish_date: date = None) -> None:
    """
    Обновляет статус парсинга и сохраняет данные Федресурса.
    Использует UPSERT, если ИНН уже есть в базе.
    
    :param inn: ИНН, по которому производился поиск.
    :param status: Новый статус обработки.
    :param case_number: Найденный номер дела (опционально).
    :param publish_date: Дата последней публикации дела (опционально).
    :return: None.
    """    
    with SessionLocal() as session:
        try:
            session.query(ParsingStatus).filter(ParsingStatus.inn == inn).update({"status": status})
            
            if case_number and publish_date:
                stmt = insert(SubjectsCaseNumbers).values(
                    inn=inn, 
                    case_number=case_number, 
                    publish_date=publish_date
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=['inn'],
                    set_={
                        "case_number": stmt.excluded.case_number,
                        "publish_date": stmt.excluded.publish_date
                    }
                )
                session.execute(stmt)
                
            session.commit()
            logging.info(f"[DB] Данные Федресурс для ИНН {inn} сохранены. Статус: {status}")
        except SQLAlchemyError as e:
            session.rollback()
            logging.error(f"[DB] Ошибка сохранения Федресурс для ИНН {inn}: {e}")

def update_kadarbitr_result(inn: str, status: str, doc_date: date = None, doc_name: str = None) -> None:
    """
    Обновляет статус парсинга и сохраняет данные Картотеки арбитражных дел.
    
    :param inn: ИНН, по которому производился поиск.
    :param status: Новый статус обработки.
    :param doc_date: Дата последнего документа из КАД (опционально).
    :param doc_name: Название последнего документа из КАД (опционально).
    :return: None.
    """
    with SessionLocal() as session:
        try:
            session.query(ParsingStatus).filter(ParsingStatus.inn == inn).update({"status": status})
            
            if doc_date and doc_name:
                stmt = insert(SubjectsReasonBankruptcy).values(
                    inn=inn,
                    last_document_date=doc_date,
                    last_document_name=doc_name
                )
                stmt = stmt.on_conflict_do_update(
                    index_elements=['inn'],
                    set_={
                        "last_document_date": stmt.excluded.last_document_date,
                        "last_document_name": stmt.excluded.last_document_name
                    }
                )
                session.execute(stmt)
                
            session.commit()
            logging.info(f"[DB] Данные КАД для ИНН {inn} сохранены. Статус: {status}")
        except SQLAlchemyError as e:
            session.rollback()
            logging.error(f"[DB] Ошибка сохранения КАД для ИНН {inn}: {e}")