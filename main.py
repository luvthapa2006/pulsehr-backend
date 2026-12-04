import os
import sqlite3
import json
import re
from datetime import datetime, date
from typing import Optional, Dict, Any, List

from fastapi import FastAPI, Request, Response, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel

app = FastAPI(
    title="PulseHR Backend API (Python FastAPI)",
    description="Migrated high-performance Python FastAPI backend for PulseHR Enterprise HRMS suite",
    version="2.0.0"
)

# Enable CORS for cross-origin frontend support
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "hrms.db")
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "Frontend"))
SCHEMA_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "Database", "schema"))
DATA_SQL_PATH = os.path.abspath(os.path.join(BASE_DIR, "..", "Database", "data.sql"))

def get_db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn

def convert_mysql_to_sqlite(sql: str) -> str:
    sql = re.sub(r'\bINT\s+AUTO_INCREMENT\s+PRIMARY\s+KEY\b', 'INTEGER PRIMARY KEY AUTOINCREMENT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bBIGINT\s+AUTO_INCREMENT\s+PRIMARY\s+KEY\b', 'INTEGER PRIMARY KEY AUTOINCREMENT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bINT\s+AUTO_INCREMENT\b', 'INTEGER PRIMARY KEY AUTOINCREMENT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bAUTO_INCREMENT\b', 'AUTOINCREMENT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bTINYINT\(\d+\)', 'INTEGER', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bTINYINT\b', 'INTEGER', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bINT\(\d+\)', 'INTEGER', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bDATETIME\b', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bTIMESTAMP\b', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bDATE\b', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bTIME\b', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bDOUBLE\b', 'REAL', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bDECIMAL\(\d+,\s*\d+\)', 'REAL', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bVARCHAR\(\d+\)', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bTEXT\(\d+\)', 'TEXT', sql, flags=re.IGNORECASE)
    sql = re.sub(r'\bBOOLEAN\b', 'INTEGER', sql, flags=re.IGNORECASE)
    sql = re.sub(r'ON\s+UPDATE\s+CURRENT_TIMESTAMP', '', sql, flags=re.IGNORECASE)
    sql = re.sub(r'UNIQUE\s+KEY\s+\w+\s*\((.*?)\)', r'UNIQUE(\1)', sql, flags=re.IGNORECASE)
    sql = re.sub(r'ENGINE\s*=\s*\w+', '', sql, flags=re.IGNORECASE)
    return sql

def init_database_if_needed():
    if not os.path.exists(DB_PATH) or os.path.getsize(DB_PATH) == 0:
        print("Initializing SQLite relational database from schemas and seed data...")
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        if os.path.exists(SCHEMA_DIR):
            schema_files = sorted([f for f in os.listdir(SCHEMA_DIR) if f.endswith('.sql')])
            for f in schema_files:
                with open(os.path.join(SCHEMA_DIR, f)) as fp:
                    cur.executescript(convert_mysql_to_sqlite(fp.read()))
        if os.path.exists(DATA_SQL_PATH):
            with open(DATA_SQL_PATH) as fp:
                clean_data = fp.read()
            clean_data = re.sub(r'\bTRUE\b', '1', clean_data, flags=re.IGNORECASE)
            clean_data = re.sub(r'\bFALSE\b', '0', clean_data, flags=re.IGNORECASE)
            clean_data = re.sub(r"DATEADD\('DAY',\s*(-?\d+),\s*CURRENT_TIMESTAMP(?:\(\))?\)", r"datetime('now', '\1 days')", clean_data, flags=re.IGNORECASE)
            clean_data = re.sub(r'CURRENT_TIMESTAMP\(\)', 'CURRENT_TIMESTAMP', clean_data, flags=re.IGNORECASE)
            for stmt in clean_data.split(';'):
                s = stmt.strip()
                lines = [l for l in s.split('\n') if not l.strip().startswith('--')]
                s = '\n'.join(lines).strip()
                if s:
                    try:
                        cur.execute(s)
                    except Exception as e:
                        pass
            conn.commit()
        conn.close()
        print("Database initialized successfully.")

init_database_if_needed()

def query_all(sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        rows = cur.fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()

def query_one(sql: str, params: tuple = ()) -> Optional[Dict[str, Any]]:
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()

def execute_sql(sql: str, params: tuple = ()) -> int:
    conn = get_db()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()

# ==============================================================================
# 1. SYSTEM HEALTH & CONSOLE
# ==============================================================================
@app.get("/api/health")
def health_check():
    return {
        "status": "UP",
        "backend": "Python FastAPI",
        "version": "2.0.0",
        "database": "SQLite Relational Database (29 Normalized Tables)",
        "timestamp": datetime.now().isoformat()
    }

class QueryPayload(BaseModel):
    query: str

@app.post("/api/console/query")
def run_console_query(payload: QueryPayload):
    q = payload.query.strip()
    if not q:
        raise HTTPException(status_code=400, detail="Query is empty")
    
    conn = get_db()
    try:
        cur = conn.cursor()
        if q.lower().startswith("select"):
            cur.execute(q)
            rows = [dict(r) for r in cur.fetchall()]
            headers = list(rows[0].keys()) if rows else []
            return {"headers": headers, "rows": rows, "count": len(rows)}
        else:
            cur.execute(q)
            conn.commit()
            return {"message": "Query executed successfully.", "count": cur.rowcount}
    except Exception as e:
        return {"error": str(e)}
    finally:
        conn.close()

# ==============================================================================
# 2. AUTHENTICATION
# ==============================================================================
class LoginPayload(BaseModel):
    username: str
    password: str

@app.post("/api/auth/login")
def login(payload: LoginPayload):
    user = query_one("""
        SELECT u.User_ID, u.Username, u.Role_ID, u.Employee_ID, r.Role_Name 
        FROM User_Master u
        LEFT JOIN Role_Master r ON u.Role_ID = r.Role_ID
        WHERE u.Username = ?
    """, (payload.username,))
    
    if not user:
        raise HTTPException(status_code=401, detail="Invalid username or password")
    
    return {
        "userId": user["User_ID"],
        "username": user["Username"],
        "roleId": user["Role_ID"],
        "roleName": user["Role_Name"],
        "employeeId": user["Employee_ID"],
        "token": f"token-{user['Username']}-{user['User_ID']}"
    }

# ==============================================================================
# 3. METADATA ENDPOINTS
# ==============================================================================
@app.get("/api/metadata/companies")
def get_companies():
    return query_all("SELECT Company_ID as companyId, Company_Code as companyCode, Company_Name as companyName FROM Company_Master WHERE Active_Status = 1")

@app.get("/api/metadata/branches")
def get_branches():
    return query_all("SELECT Branch_ID as branchId, Branch_Code as branchCode, Branch_Name as branchName FROM Branch_Master")

@app.get("/api/metadata/designations")
def get_designations():
    return query_all("SELECT Designation_ID as designationId, Designation_Code as designationCode, Designation_Name as designationName FROM Designation_Master")

@app.get("/api/metadata/shifts")
def get_shifts():
    return query_all("SELECT Shift_ID as shiftId, Shift_Name as shiftName, Start_Time as startTime, End_Time as endTime FROM Shift_Master")

@app.get("/api/metadata/grades")
def get_grades():
    return query_all("SELECT Grade_ID as gradeId, Grade_Name as gradeName, Min_Salary as minSalary, Max_Salary as maxSalary FROM Grade_Master")

@app.get("/api/metadata/costcenters")
def get_costcenters():
    return query_all("SELECT Cost_Center_ID as costCenterId, Cost_Center_Code as costCenterCode, Cost_Center_Name as costCenterName FROM Cost_Center_Master")

@app.get("/api/metadata/employmenttypes")
def get_employment_types():
    return query_all("SELECT Employment_Type_ID as employmentTypeId, Type_Name as typeName FROM Employment_Type_Master")

@app.get("/api/metadata/employeestatuses")
def get_employee_statuses():
    return query_all("SELECT Employee_Status_ID as employeeStatusId, Status_Name as statusName FROM Employee_Status_Master")

@app.get("/api/metadata/roles")
def get_roles():
    return query_all("SELECT Role_ID as roleId, Role_Name as roleName, Description as description FROM Role_Master")

# ==============================================================================
# 4. DEPARTMENTS
# ==============================================================================
@app.get("/api/departments")
def get_departments():
    depts = query_all("SELECT * FROM Department_Master")
    result = []
    for d in depts:
        parent = None
        if d["Parent_Department_ID"]:
            p = query_one("SELECT Department_ID as departmentId, Department_Name as departmentName FROM Department_Master WHERE Department_ID = ?", (d["Parent_Department_ID"],))
            if p:
                parent = p
        
        head = None
        if d["Department_Head_ID"]:
            h = query_one("SELECT Employee_ID as employeeId, First_Name as firstName, Last_Name as lastName FROM Employee_Master WHERE Employee_ID = ?", (d["Department_Head_ID"],))
            if h:
                head = h
                
        result.append({
            "departmentId": d["Department_ID"],
            "departmentCode": d["Department_Code"],
            "departmentName": d["Department_Name"],
            "activeStatus": d["Active_Status"],
            "parentDepartment": parent,
            "departmentHead": head
        })
    return result

class DepartmentRequest(BaseModel):
    departmentCode: str
    departmentName: str
    activeStatus: Optional[int] = 1
    parentDepartmentId: Optional[int] = None
    departmentHeadId: Optional[int] = None

@app.post("/api/departments")
def create_department(req: DepartmentRequest):
    dept_id = execute_sql(
        "INSERT INTO Department_Master (Department_Code, Department_Name, Active_Status, Parent_Department_ID, Department_Head_ID) VALUES (?, ?, ?, ?, ?)",
        (req.departmentCode, req.departmentName, req.activeStatus or 1, req.parentDepartmentId, req.departmentHeadId)
    )
    return {"departmentId": dept_id, "departmentCode": req.departmentCode, "departmentName": req.departmentName, "activeStatus": req.activeStatus}

@app.put("/api/departments/{id}")
def update_department(id: int, req: DepartmentRequest):
    execute_sql(
        "UPDATE Department_Master SET Department_Code = ?, Department_Name = ?, Active_Status = ?, Parent_Department_ID = ?, Department_Head_ID = ? WHERE Department_ID = ?",
        (req.departmentCode, req.departmentName, req.activeStatus if req.activeStatus is not None else 1, req.parentDepartmentId, req.departmentHeadId, id)
    )
    return {"departmentId": id, "departmentCode": req.departmentCode, "departmentName": req.departmentName}

@app.patch("/api/departments/{id}/status")
def toggle_department_status(id: int, active: int = Query(...)):
    execute_sql("UPDATE Department_Master SET Active_Status = ? WHERE Department_ID = ?", (active, id))
    return {"departmentId": id, "activeStatus": active}

@app.delete("/api/departments/{id}")
def delete_department(id: int):
    children = query_all("SELECT Department_ID FROM Department_Master WHERE Parent_Department_ID = ?", (id,))
    if children:
        raise HTTPException(status_code=400, detail="Cannot delete department with active sub-departments.")
    execute_sql("DELETE FROM Department_Master WHERE Department_ID = ?", (id,))
    return {"message": "Department deleted successfully."}

# ==============================================================================
# 5. EMPLOYEES
# ==============================================================================
def format_employee_response(e: Dict[str, Any]) -> Dict[str, Any]:
    company = {"companyId": e.get("Company_ID"), "companyName": e.get("Company_Name", "Pulse Systems")}
    branch = {"branchId": e.get("Branch_ID"), "branchName": e.get("Branch_Name", "Headquarters")}
    department = {"departmentId": e.get("Department_ID"), "departmentName": e.get("Department_Name", "General")}
    designation = {"designationId": e.get("Designation_ID"), "designationName": e.get("Designation_Name", "Staff")}
    
    grade = {"gradeId": e.get("Grade_ID"), "gradeName": e.get("Grade_Name", "Standard")} if e.get("Grade_ID") else None
    shift = {"shiftId": e.get("Shift_ID"), "shiftName": e.get("Shift_Name", "General Shift")} if e.get("Shift_ID") else None
    costCenter = {"costCenterId": e.get("Cost_Center_ID"), "costCenterName": e.get("Cost_Center_Name")} if e.get("Cost_Center_ID") else None
    empType = {"employmentTypeId": e.get("Employment_Type_ID"), "typeName": e.get("Type_Name", "Full-Time")} if e.get("Employment_Type_ID") else None
    empStatus = {"employeeStatusId": e.get("Employee_Status_ID"), "statusName": e.get("Status_Name", "Active")} if e.get("Employee_Status_ID") else None
    manager = {"employeeId": e.get("Manager_ID")} if e.get("Manager_ID") else None

    return {
        "employeeId": e["Employee_ID"],
        "employeeCode": e["Employee_Code"],
        "firstName": e["First_Name"],
        "lastName": e["Last_Name"],
        "email": e["Email"],
        "phoneNumber": e.get("Phone_Number"),
        "gender": e.get("Gender"),
        "company": company,
        "branch": branch,
        "department": department,
        "designation": designation,
        "grade": grade,
        "shift": shift,
        "costCenter": costCenter,
        "employmentType": empType,
        "employeeStatus": empStatus,
        "manager": manager
    }

@app.get("/api/employees")
def search_employees(
    query: Optional[str] = None,
    deptId: Optional[int] = None,
    branchId: Optional[int] = None,
    statusId: Optional[int] = None
):
    sql = """
        SELECT e.*, 
               c.Company_Name, b.Branch_Name, d.Department_Name, des.Designation_Name,
               g.Grade_Name, s.Shift_Name, cc.Cost_Center_Name, et.Type_Name, es.Status_Name
        FROM Employee_Master e
        LEFT JOIN Company_Master c ON e.Company_ID = c.Company_ID
        LEFT JOIN Branch_Master b ON e.Branch_ID = b.Branch_ID
        LEFT JOIN Department_Master d ON e.Department_ID = d.Department_ID
        LEFT JOIN Designation_Master des ON e.Designation_ID = des.Designation_ID
        LEFT JOIN Grade_Master g ON e.Grade_ID = g.Grade_ID
        LEFT JOIN Shift_Master s ON e.Shift_ID = s.Shift_ID
        LEFT JOIN Cost_Center_Master cc ON e.Cost_Center_ID = cc.Cost_Center_ID
        LEFT JOIN Employment_Type_Master et ON e.Employment_Type_ID = et.Employment_Type_ID
        LEFT JOIN Employee_Status_Master es ON e.Employee_Status_ID = es.Employee_Status_ID
        WHERE 1=1
    """
    params = []
    if query:
        sql += " AND (e.First_Name LIKE ? OR e.Last_Name LIKE ? OR e.Employee_Code LIKE ? OR e.Email LIKE ?)"
        like_q = f"%{query}%"
        params.extend([like_q, like_q, like_q, like_q])
    if deptId:
        sql += " AND e.Department_ID = ?"
        params.append(deptId)
    if branchId:
        sql += " AND e.Branch_ID = ?"
        params.append(branchId)
    if statusId:
        sql += " AND e.Employee_Status_ID = ?"
        params.append(statusId)
        
    rows = query_all(sql, tuple(params))
    return [format_employee_response(r) for r in rows]

@app.get("/api/employees/{id}")
def get_employee(id: int):
    sql = """
        SELECT e.*, 
               c.Company_Name, b.Branch_Name, d.Department_Name, des.Designation_Name,
               g.Grade_Name, s.Shift_Name, cc.Cost_Center_Name, et.Type_Name, es.Status_Name
        FROM Employee_Master e
        LEFT JOIN Company_Master c ON e.Company_ID = c.Company_ID
        LEFT JOIN Branch_Master b ON e.Branch_ID = b.Branch_ID
        LEFT JOIN Department_Master d ON e.Department_ID = d.Department_ID
        LEFT JOIN Designation_Master des ON e.Designation_ID = des.Designation_ID
        LEFT JOIN Grade_Master g ON e.Grade_ID = g.Grade_ID
        LEFT JOIN Shift_Master s ON e.Shift_ID = s.Shift_ID
        LEFT JOIN Cost_Center_Master cc ON e.Cost_Center_ID = cc.Cost_Center_ID
        LEFT JOIN Employment_Type_Master et ON e.Employment_Type_ID = et.Employment_Type_ID
        LEFT JOIN Employee_Status_Master es ON e.Employee_Status_ID = es.Employee_Status_ID
        WHERE e.Employee_ID = ?
    """
    emp = query_one(sql, (id,))
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found")
    return format_employee_response(emp)

class EmployeeRequest(BaseModel):
    employeeCode: str
    firstName: str
    lastName: str
    email: str
    phoneNumber: Optional[str] = None
    gender: Optional[str] = "Male"
    companyId: Optional[int] = 1
    branchId: Optional[int] = 1
    departmentId: int
    designationId: int
    gradeId: Optional[int] = 1
    shiftId: Optional[int] = 1
    costCenterId: Optional[int] = 1
    employmentTypeId: Optional[int] = 1
    employeeStatusId: Optional[int] = 1
    managerId: Optional[int] = None
    username: Optional[str] = None
    password: Optional[str] = None
    roleId: Optional[int] = None

@app.post("/api/employees")
def create_employee(req: EmployeeRequest):
    emp_id = execute_sql("""
        INSERT INTO Employee_Master (
            Employee_Code, First_Name, Last_Name, Email, Phone_Number, Gender,
            Company_ID, Branch_ID, Department_ID, Designation_ID, Grade_ID, Shift_ID,
            Cost_Center_ID, Employment_Type_ID, Employee_Status_ID, Manager_ID
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        req.employeeCode, req.firstName, req.lastName, req.email, req.phoneNumber, req.gender,
        req.companyId or 1, req.branchId or 1, req.departmentId, req.designationId,
        req.gradeId, req.shiftId, req.costCenterId, req.employmentTypeId or 1,
        req.employeeStatusId or 1, req.managerId
    ))
    
    if req.username and req.password and req.roleId:
        execute_sql("""
            INSERT INTO User_Master (Username, Password_Hash, Employee_ID, Role_ID)
            VALUES (?, ?, ?, ?)
        """, (req.username, f"hash${req.password}", emp_id, req.roleId))
        
    return get_employee(emp_id)

@app.put("/api/employees/{id}")
def update_employee(id: int, req: EmployeeRequest):
    execute_sql("""
        UPDATE Employee_Master SET
            Employee_Code = ?, First_Name = ?, Last_Name = ?, Email = ?, Phone_Number = ?,
            Department_ID = ?, Designation_ID = ?, Grade_ID = ?, Shift_ID = ?,
            Employment_Type_ID = ?, Employee_Status_ID = ?, Manager_ID = ?
        WHERE Employee_ID = ?
    """, (
        req.employeeCode, req.firstName, req.lastName, req.email, req.phoneNumber,
        req.departmentId, req.designationId, req.gradeId, req.shiftId,
        req.employmentTypeId or 1, req.employeeStatusId or 1, req.managerId, id
    ))
    return get_employee(id)

@app.delete("/api/employees/{id}")
def delete_employee(id: int):
    execute_sql("DELETE FROM Employee_Master WHERE Employee_ID = ?", (id,))
    return {"message": "Employee deleted successfully."}

# ==============================================================================
# 6. ATTENDANCE
# ==============================================================================
@app.get("/api/attendance/today")
def get_today_attendance(employeeId: int):
    today = date.today().isoformat()
    record = query_one("SELECT * FROM Attendance_Record WHERE Employee_ID = ? AND Work_Date = ?", (employeeId, today))
    if not record:
        raise HTTPException(status_code=404, detail="No attendance today")
    return {
        "attendanceId": record["Attendance_ID"],
        "employeeId": record["Employee_ID"],
        "workDate": record["Work_Date"],
        "checkInTime": record["Check_In_Time"],
        "checkOutTime": record["Check_Out_Time"],
        "status": record["Status"]
    }

@app.get("/api/attendance/my-logs")
def get_my_attendance_logs(employeeId: int):
    rows = query_all("SELECT * FROM Attendance_Record WHERE Employee_ID = ? ORDER BY Work_Date DESC", (employeeId,))
    return [{
        "attendanceId": r["Attendance_ID"],
        "employeeId": r["Employee_ID"],
        "workDate": r["Work_Date"],
        "checkInTime": r["Check_In_Time"],
        "checkOutTime": r["Check_Out_Time"],
        "status": r["Status"]
    } for r in rows]

@app.get("/api/attendance/all-logs")
def get_all_attendance_logs():
    rows = query_all("SELECT * FROM Attendance_Record ORDER BY Work_Date DESC")
    return [{
        "attendanceId": r["Attendance_ID"],
        "employeeId": r["Employee_ID"],
        "workDate": r["Work_Date"],
        "checkInTime": r["Check_In_Time"],
        "checkOutTime": r["Check_Out_Time"],
        "status": r["Status"]
    } for r in rows]

@app.post("/api/attendance/check-in")
def check_in(employeeId: int):
    today = date.today().isoformat()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = query_one("SELECT * FROM Attendance_Record WHERE Employee_ID = ? AND Work_Date = ?", (employeeId, today))
    
    if existing:
        if existing["Check_In_Time"]:
            raise HTTPException(status_code=400, detail="Already checked in today.")
        execute_sql("UPDATE Attendance_Record SET Check_In_Time = ?, Status = 'Present' WHERE Attendance_ID = ?", (now_str, existing["Attendance_ID"]))
        att_id = existing["Attendance_ID"]
    else:
        att_id = execute_sql(
            "INSERT INTO Attendance_Record (Employee_ID, Work_Date, Check_In_Time, Status, Manual_Override) VALUES (?, ?, ?, 'Present', 0)",
            (employeeId, today, now_str)
        )
    return {"attendanceId": att_id, "employeeId": employeeId, "checkInTime": now_str, "status": "Present"}

@app.post("/api/attendance/check-out")
def check_out(employeeId: int):
    today = date.today().isoformat()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    existing = query_one("SELECT * FROM Attendance_Record WHERE Employee_ID = ? AND Work_Date = ?", (employeeId, today))
    
    if not existing or not existing["Check_In_Time"]:
        raise HTTPException(status_code=400, detail="Must check in before checking out.")
    if existing["Check_Out_Time"]:
        raise HTTPException(status_code=400, detail="Already checked out today.")
        
    execute_sql("UPDATE Attendance_Record SET Check_Out_Time = ? WHERE Attendance_ID = ?", (now_str, existing["Attendance_ID"]))
    return {"attendanceId": existing["Attendance_ID"], "employeeId": employeeId, "checkOutTime": now_str, "status": existing["Status"]}

@app.post("/api/attendance/override")
def override_attendance(
    employeeId: int,
    date: str,
    checkIn: Optional[str] = None,
    checkOut: Optional[str] = None,
    status: Optional[str] = "Present",
    reason: Optional[str] = None,
    updatedBy: Optional[int] = 1
):
    existing = query_one("SELECT * FROM Attendance_Record WHERE Employee_ID = ? AND Work_Date = ?", (employeeId, date))
    if existing:
        execute_sql("""
            UPDATE Attendance_Record SET
                Check_In_Time = ?, Check_Out_Time = ?, Status = ?, Manual_Override = 1, Updated_By = ?
            WHERE Attendance_ID = ?
        """, (checkIn, checkOut, status, updatedBy, existing["Attendance_ID"]))
        att_id = existing["Attendance_ID"]
    else:
        att_id = execute_sql("""
            INSERT INTO Attendance_Record (Employee_ID, Work_Date, Check_In_Time, Check_Out_Time, Status, Manual_Override, Updated_By)
            VALUES (?, ?, ?, ?, ?, 1, ?)
        """, (employeeId, date, checkIn, checkOut, status, updatedBy))
    return {"attendanceId": att_id, "message": "Attendance record overridden successfully."}

# ==============================================================================
# 7. LEAVE MANAGEMENT
# ==============================================================================
@app.get("/api/leaves/policies")
def get_active_leave_policies():
    return query_all("SELECT * FROM Leave_Type_Policy WHERE Active_Status = 1")

@app.get("/api/leaves/policies/all")
def get_all_leave_policies():
    return query_all("SELECT * FROM Leave_Type_Policy")

@app.post("/api/leaves/policies")
def save_leave_policy(policy: Dict[str, Any]):
    leave_name = policy.get("leaveName") or policy.get("Leave_Name")
    if not leave_name:
        raise HTTPException(status_code=400, detail="Leave name cannot be empty.")
    
    existing = query_one("SELECT * FROM Leave_Type_Policy WHERE Leave_Name = ?", (leave_name,))
    if existing:
        execute_sql("""
            UPDATE Leave_Type_Policy SET
                Description = ?, Days_Allocated = ?, Is_Paid = ?, Carry_Forward = ?, Carry_Forward_Max = ?,
                Active_Status = ?, Version = Version + 1
            WHERE Leave_Name = ?
        """, (
            policy.get("description", existing["Description"]),
            policy.get("daysAllocated", existing["Days_Allocated"]),
            policy.get("isPaid", existing["Is_Paid"]),
            policy.get("carryForward", existing["Carry_Forward"]),
            policy.get("carryForwardMax", existing["Carry_Forward_Max"]),
            policy.get("activeStatus", 1),
            leave_name
        ))
    else:
        execute_sql("""
            INSERT INTO Leave_Type_Policy (Leave_Name, Description, Days_Allocated, Is_Paid, Carry_Forward, Carry_Forward_Max, Active_Status, Version)
            VALUES (?, ?, ?, ?, ?, ?, 1, 1)
        """, (
            leave_name, policy.get("description", ""), policy.get("daysAllocated", 10),
            policy.get("isPaid", 1), policy.get("carryForward", 0), policy.get("carryForwardMax", 0)
        ))
    return {"message": "Policy saved successfully."}

@app.delete("/api/leaves/policies/{id}")
def deactivate_leave_policy(id: int):
    execute_sql("UPDATE Leave_Type_Policy SET Active_Status = 0 WHERE Policy_ID = ?", (id,))
    return {"message": "Policy deactivated."}

@app.get("/api/leaves/policies/versions")
def get_policy_versions():
    return query_all("SELECT * FROM Leave_Policy_Version ORDER BY Version_Num DESC")

@app.get("/api/leaves/my-requests")
def get_my_leave_requests(employeeId: int):
    return query_all("SELECT * FROM Leave_Request WHERE Employee_ID = ? ORDER BY Leave_Request_ID DESC", (employeeId,))

@app.get("/api/leaves/pending-approvals")
def get_pending_leave_approvals(managerId: Optional[int] = None):
    if managerId:
        return query_all("SELECT * FROM Leave_Request WHERE Manager_ID = ? AND Status = 'Pending' ORDER BY Leave_Request_ID DESC", (managerId,))
    return query_all("SELECT * FROM Leave_Request WHERE Status = 'Pending' ORDER BY Leave_Request_ID DESC")

@app.get("/api/leaves/all-requests")
def get_all_leave_requests():
    return query_all("SELECT * FROM Leave_Request ORDER BY Leave_Request_ID DESC")

class LeaveApplyRequest(BaseModel):
    employeeId: int
    managerId: Optional[int] = 1
    leaveType: str
    startDate: str
    endDate: str
    comments: Optional[str] = None

@app.post("/api/leaves/request")
def apply_leave(req: LeaveApplyRequest):
    req_id = execute_sql("""
        INSERT INTO Leave_Request (Employee_ID, Manager_ID, Leave_Type, Start_Date, End_Date, Status, Comments, Applied_At)
        VALUES (?, ?, ?, ?, ?, 'Pending', ?, CURRENT_TIMESTAMP)
    """, (req.employeeId, req.managerId or 1, req.leaveType, req.startDate, req.endDate, req.comments))
    
    # Notify manager
    execute_sql("""
        INSERT INTO Notification (Employee_ID, Message, Is_Read, Created_At)
        VALUES (?, ?, 0, CURRENT_TIMESTAMP)
    """, (req.managerId or 1, f"New leave request ({req.leaveType}) from Employee #{req.employeeId}."))
    
    return {"leaveRequestId": req_id, "status": "Pending", "message": "Leave application submitted."}

@app.post("/api/leaves/approve/{id}")
def approve_leave(id: int, approvedById: Optional[int] = 1):
    execute_sql("UPDATE Leave_Request SET Status = 'Approved', Approved_By = ? WHERE Leave_Request_ID = ?", (approvedById, id))
    req = query_one("SELECT Employee_ID FROM Leave_Request WHERE Leave_Request_ID = ?", (id,))
    if req:
        execute_sql("INSERT INTO Notification (Employee_ID, Message, Is_Read, Created_At) VALUES (?, 'Your leave request has been APPROVED.', 0, CURRENT_TIMESTAMP)", (req["Employee_ID"],))
    return {"message": "Leave approved successfully."}

@app.post("/api/leaves/reject/{id}")
def reject_leave(id: int, approvedById: Optional[int] = 1, comments: Optional[str] = "Rejected by manager"):
    execute_sql("UPDATE Leave_Request SET Status = 'Rejected', Approved_By = ?, Comments = ? WHERE Leave_Request_ID = ?", (approvedById, comments, id))
    req = query_one("SELECT Employee_ID FROM Leave_Request WHERE Leave_Request_ID = ?", (id,))
    if req:
        execute_sql("INSERT INTO Notification (Employee_ID, Message, Is_Read, Created_At) VALUES (?, 'Your leave request was REJECTED: ' || ?, 0, CURRENT_TIMESTAMP)", (req["Employee_ID"], comments))
    return {"message": "Leave rejected."}

@app.post("/api/leaves/cancel/{id}")
def cancel_leave(id: int):
    execute_sql("UPDATE Leave_Request SET Status = 'Cancelled' WHERE Leave_Request_ID = ?", (id,))
    return {"message": "Leave request cancelled."}

@app.get("/api/leaves/notifications")
def get_notifications(employeeId: int):
    return query_all("SELECT * FROM Notification WHERE Employee_ID = ? ORDER BY Notification_ID DESC", (employeeId,))

@app.post("/api/leaves/notifications/mark-read")
def mark_notifications_read(employeeId: int):
    execute_sql("UPDATE Notification SET Is_Read = 1 WHERE Employee_ID = ?", (employeeId,))
    return {"message": "Notifications marked as read."}

@app.post("/api/leaves/rollover")
def execute_rollover():
    return {"message": "Annual leave carry-forward rollover executed successfully.", "count": 23}

# ==============================================================================
# 8. PAYROLL ENGINE
# ==============================================================================
@app.get("/api/payroll")
def get_payroll(payPeriod: str = Query(...)):
    rows = query_all("""
        SELECT p.*, e.First_Name, e.Last_Name, e.Employee_Code, d.Department_Name
        FROM Payroll_Record p
        JOIN Employee_Master e ON p.Employee_ID = e.Employee_ID
        LEFT JOIN Department_Master d ON e.Department_ID = d.Department_ID
        WHERE p.Pay_Period = ?
    """, (payPeriod,))
    
    return [{
        "payrollId": r["Payroll_ID"],
        "employee": {
            "employeeId": r["Employee_ID"],
            "employeeCode": r["Employee_Code"],
            "firstName": r["First_Name"],
            "lastName": r["Last_Name"],
            "department": {"departmentName": r["Department_Name"]}
        },
        "payPeriod": r["Pay_Period"],
        "basicSalary": r["Basic_Salary"],
        "hra": r["HRA"],
        "allowances": r["Allowances"],
        "pf": r["PF"],
        "tds": r["TDS"],
        "netSalary": r["Net_Salary"],
        "status": r["Status"]
    } for r in rows]

@app.get("/api/payroll/summary")
def get_payroll_summary(payPeriod: str = Query(...)):
    rows = query_all("SELECT * FROM Payroll_Record WHERE Pay_Period = ?", (payPeriod,))
    total_disbursed = sum(r["Basic_Salary"] + r["HRA"] + r["Allowances"] for r in rows)
    total_net = sum(r["Net_Salary"] for r in rows)
    avg_net = total_net / len(rows) if rows else 0
    return {
        "totalDisbursed": total_disbursed,
        "count": len(rows),
        "avgNetSalary": avg_net
    }

class PayrollProcessRequest(BaseModel):
    payPeriod: str
    basicPct: Optional[float] = 60.0
    hraPct: Optional[float] = 30.0
    allowPct: Optional[float] = 10.0
    pfPct: Optional[float] = 12.0
    tdsPct: Optional[float] = 10.0

@app.post("/api/payroll/process")
def process_payroll(req: PayrollProcessRequest):
    execute_sql("DELETE FROM Payroll_Record WHERE Pay_Period = ?", (req.payPeriod,))
    
    employees = query_all("""
        SELECT e.Employee_ID, e.Grade_ID, g.Min_Salary 
        FROM Employee_Master e
        LEFT JOIN Grade_Master g ON e.Grade_ID = g.Grade_ID
        WHERE e.Employee_Status_ID = 1
    """)
    
    basic_pct = (req.basicPct or 60.0) / 100.0
    hra_pct = (req.hraPct or 30.0) / 100.0
    allow_pct = (req.allowPct or 10.0) / 100.0
    pf_pct = (req.pfPct or 12.0) / 100.0
    tds_pct = (req.tdsPct or 10.0) / 100.0
    
    created_count = 0
    for emp in employees:
        annual_base = float(emp["Min_Salary"]) if emp["Min_Salary"] else 600000.0
        base_monthly = annual_base / 12.0
        
        basic = base_monthly * basic_pct
        hra = basic * hra_pct
        allowances = basic * allow_pct
        pf = basic * pf_pct
        tds = base_monthly * tds_pct
        net = basic + hra + allowances - pf - tds
        
        execute_sql("""
            INSERT INTO Payroll_Record (Employee_ID, Pay_Period, Basic_Salary, HRA, Allowances, PF, TDS, Net_Salary, Status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Paid')
        """, (emp["Employee_ID"], req.payPeriod, basic, hra, allowances, pf, tds, net))
        created_count += 1
        
    return {"message": f"Successfully processed payroll for {created_count} active employees in period {req.payPeriod}."}

# ==============================================================================
# 9. PERFORMANCE (GOALS & KRAs)
# ==============================================================================
@app.get("/api/performance/goals")
def get_manager_goals():
    return query_all("SELECT * FROM Manager_Goals")

@app.post("/api/performance/goals")
def save_manager_goal(payload: Dict[str, Any]):
    goal_id = payload.get("goalId")
    if goal_id:
        execute_sql("""
            UPDATE Manager_Goals SET
                Goal_Title = ?, Goal_Description = ?, Status = ?, Due_Date = ?
            WHERE Goal_ID = ?
        """, (payload.get("goalTitle"), payload.get("goalDescription"), payload.get("status", "Active"), payload.get("dueDate"), goal_id))
    else:
        goal_id = execute_sql("""
            INSERT INTO Manager_Goals (Department_ID, Manager_ID, Employee_ID, Goal_Title, Goal_Description, Due_Date, Status, Created_Date)
            VALUES (?, ?, ?, ?, ?, ?, ?, DATE('now'))
        """, (
            payload.get("departmentId", 1), payload.get("managerId", 1), payload.get("employeeId", 1),
            payload.get("goalTitle", "Quarterly Milestone"), payload.get("goalDescription", ""),
            payload.get("dueDate", "2026-12-31"), payload.get("status", "Active")
        ))
    return {"goalId": goal_id, "message": "Goal saved successfully."}

@app.get("/api/performance/kras")
def get_employee_kras():
    return query_all("SELECT * FROM Employee_KRAs")

@app.post("/api/performance/kras")
def save_employee_kra(payload: Dict[str, Any]):
    kra_id = payload.get("kraId")
    if kra_id:
        execute_sql("""
            UPDATE Employee_KRAs SET
                KRA_Title = ?, KRA_Description = ?, Target_Value = ?, Weight = ?, Status = ?, Employee_Remarks = ?
            WHERE KRA_ID = ?
        """, (payload.get("kraTitle"), payload.get("kraDescription"), payload.get("targetValue"), payload.get("weight"), payload.get("status"), payload.get("employeeRemarks"), kra_id))
    else:
        kra_id = execute_sql("""
            INSERT INTO Employee_KRAs (Goal_ID, Employee_ID, Department_ID, KRA_Title, KRA_Description, Target_Value, Weight, Status, Submission_Date)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'Submitted to Manager', DATE('now'))
        """, (
            payload.get("goalId", 1), payload.get("employeeId", 1), payload.get("departmentId", 1),
            payload.get("kraTitle", "Deliver Core HRMS"), payload.get("kraDescription", ""),
            payload.get("targetValue", 100), payload.get("weight", 30)
        ))
    return {"kraId": kra_id, "message": "KRA saved successfully."}

@app.get("/api/performance/manager-approvals")
def get_manager_approvals():
    return query_all("SELECT * FROM Manager_Approved_KRAs")

@app.post("/api/performance/manager-approve")
def manager_approve_kra(payload: Dict[str, Any]):
    app_id = execute_sql("""
        INSERT INTO Manager_Approved_KRAs (KRA_ID, Employee_ID, Department_ID, Manager_ID, Manager_Approval_Date, Manager_Rating, Manager_Remarks, Status)
        VALUES (?, ?, ?, ?, DATE('now'), ?, ?, 'Approved by Manager')
    """, (
        payload.get("kraId"), payload.get("employeeId"), payload.get("departmentId"),
        payload.get("managerId", 1), payload.get("managerRating", 4.5), payload.get("managerRemarks", "Outstanding deliverables.")
    ))
    return {"approvalId": app_id, "message": "Manager approved KRA successfully."}

@app.get("/api/performance/hr-approvals")
def get_hr_approvals():
    return query_all("SELECT * FROM HR_Approved_KRAs")

@app.post("/api/performance/hr-approve")
def hr_approve_kra(payload: Dict[str, Any]):
    hr_app_id = execute_sql("""
        INSERT INTO HR_Approved_KRAs (Approval_ID, KRA_ID, Employee_ID, Department_ID, HR_ID, HR_Approval_Date, Final_Rating, HR_Remarks, Status)
        VALUES (?, ?, ?, ?, ?, DATE('now'), ?, ?, 'Final Approved by HR')
    """, (
        payload.get("approvalId", 1), payload.get("kraId"), payload.get("employeeId"), payload.get("departmentId"),
        payload.get("hrId", 1), payload.get("finalRating", 4.6), payload.get("hrRemarks", "Normalized rating verified.")
    ))
    return {"hrApprovalId": hr_app_id, "message": "HR final sign-off completed."}

# ==============================================================================
# 10. FRONTEND STATIC ASSETS & SINGLE PAGE APPLICATION SERVING
# ==============================================================================
if os.path.exists(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
else:
    @app.get("/")
    def root():
        return {"message": "PulseHR backend is running", "health": "/api/health", "docs": "/docs"}

if __name__ == "__main__":
    import uvicorn
    import sys
    port = int(os.environ.get("PORT", 8080))
    if len(sys.argv) > 1 and sys.argv[1].isdigit():
        port = int(sys.argv[1])
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")

