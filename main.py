import shutil
import uuid
import os
import json
from fastapi import FastAPI, UploadFile, File, BackgroundTasks, HTTPException, Depends, Request, Form, status
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from typing import List, Optional

from config import UPLOAD_DIR, REPORTS_DIR
from document_processing import process_file
from vectorization_utils import init_db, save_document_vector
from auth_utils import init_user_db, verify_password, create_access_token, decode_access_token, get_user, get_all_users, create_user, delete_user_by_id
from report_generator import ReportGenerator

app = FastAPI(title="HR Eval System")

app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# --- DEPENDENCIES (Защита) ---

async def get_current_user(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return None
    
    payload = decode_access_token(token)
    if not payload:
        return None
        
    username = payload.get("sub")
    user = get_user(username)
    return user # Возвращает объект sqlite3.Row или None

async def login_required(request: Request, user = Depends(get_current_user)):
    if not user:
        raise HTTPException(status_code=status.HTTP_307_TEMPORARY_REDIRECT, detail="/login")
    return user

async def admin_required(user = Depends(login_required)):
    if user['role'] != 'admin':
        raise HTTPException(status_code=403, detail="Требуются права администратора")
    return user

# --- STARTUP ---
@app.on_event("startup")
def startup_event():
    init_db()       # Векторная БД
    init_user_db()  # БД пользователей

# --- AUTH ROUTES ---

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    user = get_user(username)
    if not user or not verify_password(password, user['hashed_password']):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Неверный логин или пароль"})
    
    # Создаем токен
    access_token = create_access_token(data={"sub": user['username'], "role": user['role']})
    
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    return response

@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login")
    response.delete_cookie("access_token")
    return response

# --- ADMIN ROUTES ---

@app.get("/admin", response_class=HTMLResponse)
async def admin_panel(request: Request, user = Depends(admin_required)):
    users = get_all_users()
    return templates.TemplateResponse("admin.html", {"request": request, "user": user, "users": users})

@app.post("/admin/create-user")
async def admin_create_user(
    username: str = Form(...), 
    password: str = Form(...), 
    role: str = Form(...),
    admin = Depends(admin_required)
):
    if create_user(username, password, role):
        return RedirectResponse(url="/admin", status_code=302)
    else:
        # В идеале вернуть ошибку, но для простоты редирект
        return RedirectResponse(url="/admin?error=exists", status_code=302)

@app.post("/admin/delete-user/{user_id}")
async def admin_delete_user(user_id: int, admin = Depends(admin_required)):
    # Не даем удалить самого себя (простая проверка)
    if admin['id'] == user_id:
        return JSONResponse({"error": "Нельзя удалить себя"}, status_code=400)
        
    delete_user_by_id(user_id)
    return JSONResponse({"status": "deleted"})

# --- APP ROUTES ---

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    if exc.status_code == 307:
        return RedirectResponse(url=exc.detail)
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request, user = Depends(login_required)):
    return templates.TemplateResponse("index.html", {"request": request, "user": user})

@app.post("/upload-files/")
async def upload_files(
    files: List[UploadFile] = File(...), 
    user = Depends(login_required) # Защита маршрута
):
    session_id = str(uuid.uuid4())
    session_upload_dir = UPLOAD_DIR / session_id
    session_upload_dir.mkdir(exist_ok=True)
    
    combined_text = ""
    
    for file in files:
        file_path = session_upload_dir / file.filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        text = process_file(str(file_path))
        combined_text += f"\n--- Document: {file.filename} ---\n{text}"
        save_document_vector(file.filename, text)
    
    with open(session_upload_dir / "full_text.txt", "w", encoding='utf-8') as f:
        f.write(combined_text)
        
    return {"session_id": session_id, "message": "Files uploaded"}

@app.post("/start-report-generation/{session_id}")
async def start_report(
    session_id: str, 
    background_tasks: BackgroundTasks,
    user = Depends(login_required) # Защита
):
    session_upload_dir = UPLOAD_DIR / session_id
    text_path = session_upload_dir / "full_text.txt"
    
    if not text_path.exists():
        raise HTTPException(status_code=404, detail="Session files not found")
        
    with open(text_path, 'r', encoding='utf-8') as f:
        text = f.read()
        
    background_tasks.add_task(run_generation_task, session_id, text)
    return {"status": "started", "session_id": session_id}

# Вспомогательная функция для таска (без изменений)
async def run_generation_task(session_id: str, text: str):
    generator = ReportGenerator(session_id, text)
    await generator.run_pipeline()

@app.get("/report-status/{session_id}")
async def get_status(session_id: str, user = Depends(login_required)):
    status_file = REPORTS_DIR / f"session_{session_id}" / "status.json"
    if not status_file.exists():
        return {"stage": "pending", "progress": 0}
        
    with open(status_file, 'r', encoding='utf-8') as f:
        return json.load(f)

@app.get("/download-report/{session_id}")
async def download_report(session_id: str, type: str = "pdf", user = Depends(login_required)):
    session_dir = REPORTS_DIR / f"session_{session_id}"
    
    if type == "pdf":
        file_path = session_dir / "final_report.pdf"
        media_type = "application/pdf"
        filename = f"report_{session_id}.pdf"
    else:
        file_path = session_dir / "report_draft.md"
        media_type = "text/markdown"
        filename = f"report_{session_id}.md"
        
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Report not ready")
    
    return FileResponse(file_path, media_type=media_type, filename=filename)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)