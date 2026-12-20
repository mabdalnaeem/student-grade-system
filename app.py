import io
import pandas as pd
import streamlit as st

from data_handler import load_data, save_data
from students import add_student, delete_student
from courses import (
    add_course,
    enroll_student,
    drop_course,
    get_credit_limit,
    get_enrolled_credits,
    get_course_enrollment_count,
    MAX_STUDENTS_PER_COURSE,
)
from grades import calculate_gpa

# Optional helpers from grades.py with safe fallbacks
try:
    from grades import score_to_grade_points
except ImportError:
    def score_to_grade_points(score: float):
        if score >= 95:
            return "A+", 4.0
        elif score >= 90:
            return "A", 4.0
        elif score >= 85:
            return "B+", 3.5
        elif score >= 80:
            return "B", 3.0
        elif score >= 75:
            return "C+", 2.5
        elif score >= 70:
            return "C", 2.0
        elif score >= 65:
            return "D+", 1.5
        elif score >= 60:
            return "D", 1.0
        return "F", 0.0

try:
    from grades import assign_grade
except ImportError:
    def assign_grade(data, student_id, course_code, raw_score):
        if student_id not in data["students"]:
            return False, "Student ID not found."
        if course_code not in data["students"][student_id]["courses"]:
            return False, f"Student is not enrolled in {course_code}."
        try:
            score = float(str(raw_score).strip())
        except (ValueError, TypeError):
            return False, "Invalid score! Please enter a numeric value between 0 and 100."
        if score < 0 or score > 100:
            return False, "Score out of range! Must be between 0 and 100."
        data["students"][student_id]["courses"][course_code] = round(score, 2)
        save_data(data)
        letter, pts = score_to_grade_points(score)
        return True, f"Saved grade {score:.2f} ({letter} / {pts:.1f} pts) for {course_code}."


# ==============================================================================
# PAGE CONFIGURATION
# ==============================================================================
st.set_page_config(
    page_title="ECU Student Information & Grade Management System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)


# ==============================================================================
# HELPER FUNCTIONS (SECURITY & FORMATTING)
# ==============================================================================
def sanitize_csv_cell(value):
    """Prevents CSV/Excel formula injection (cells starting with =, +, -, @)."""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@"):
        return "'" + text
    return text


def build_safe_csv(df: pd.DataFrame) -> bytes:
    """Sanitizes all string cells and exports UTF-8-SIG CSV for clean Excel opening."""
    safe_df = df.copy()
    for col in safe_df.columns:
        safe_df[col] = safe_df[col].apply(sanitize_csv_cell)
    return safe_df.to_csv(index=False).encode("utf-8-sig")


def compute_campus_avg_gpa(data: dict) -> float:
    """Computes average GPA across all students who have at least one graded course."""
    gpas = []
    for sid, s_info in data.get("students", {}).items():
        if any(sc is not None for sc in s_info.get("courses", {}).values()):
            gpas.append(calculate_gpa(data, sid))
    return round(sum(gpas) / len(gpas), 2) if gpas else 0.0


# ==============================================================================
# ROLE-BASED THEME & PURE CSS STYLING (CLOUD & IFRAME SAFE)
# ==============================================================================
ROLE_THEMES = {
    "Admin": {
        "primary": "#2563EB",
        "accent": "#06B6D4",
        "glow": "rgba(6, 182, 212, 0.22)",
        "bg_grad": "radial-gradient(circle at 15% 15%, #0c2348 0%, #071022 55%, #040914 100%)",
        "badge_bg": "linear-gradient(135deg, #2563EB, #06B6D4)",
        "label": "● ADMIN MODE",
    },
    "Doctor": {
        "primary": "#059669",
        "accent": "#10B981",
        "glow": "rgba(16, 185, 129, 0.22)",
        "bg_grad": "radial-gradient(circle at 15% 15%, #06382b 0%, #071022 55%, #040914 100%)",
        "badge_bg": "linear-gradient(135deg, #059669, #10B981)",
        "label": "● DOCTOR MODE",
    },
    "Student": {
        "primary": "#7C3AED",
        "accent": "#EC4899",
        "glow": "rgba(139, 92, 246, 0.24)",
        "bg_grad": "radial-gradient(circle at 15% 15%, #2a144d 0%, #071022 55%, #040914 100%)",
        "badge_bg": "linear-gradient(135deg, #7C3AED, #EC4899)",
        "label": "● STUDENT MODE",
    },
}

ROLE_MENUS = {
    "Admin": [
        "Overview & Students",
        "Courses & Enrollment",
        "Grade Entry",
        "Student Transcript",
    ],
    "Doctor": [
        "Grade Entry",
        "Student Transcript",
    ],
    "Student": [
        "Student Transcript",
    ],
}

if "role" not in st.session_state:
    st.session_state.role = "Admin"
if "menu" not in st.session_state:
    st.session_state.menu = ROLE_MENUS[st.session_state.role][0]

# Ensure current menu is allowed for active role
if st.session_state.menu not in ROLE_MENUS[st.session_state.role]:
    st.session_state.menu = ROLE_MENUS[st.session_state.role][0]

role = st.session_state.role
theme = ROLE_THEMES[role]

BLACK_CURSOR_SVG = (
    "url(\"data:image/svg+xml;utf8,"
    "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'>"
    "<path fill='%23000000' stroke='%23FFFFFF' stroke-width='1.5' d='M4 2 L4 19 L9 14.5 L12.5 21 L15 19.7 L11.5 13 L18 13 Z'/>"
    "</svg>\") 4 2, auto"
)

st.markdown(
    f"""
    <style>
    /* Unified custom black cursor across all elements (no hover flicker) */
    html, body, [class*="st-"], button, a, input, select, textarea, label, div {{
        cursor: {BLACK_CURSOR_SVG} !important;
    }}

    /* Dynamic full-page role background */
    .stApp {{
        background: {theme["bg_grad"]};
        color: #F8FAFC;
        transition: background 0.45s ease;
    }}

    section[data-testid="stSidebar"] {{
        background: rgba(10, 18, 36, 0.94);
        border-right: 1px solid rgba(148, 163, 184, 0.16);
    }}

    /* Role status banner */
    .role-banner {{
        background: {theme["badge_bg"]};
        color: #FFFFFF;
        font-weight: 800;
        font-size: 0.85rem;
        letter-spacing: 0.06em;
        padding: 10px 14px;
        border-radius: 12px;
        text-align: center;
        margin-bottom: 14px;
        box-shadow: 0 6px 20px {theme["glow"]};
    }}

    /* KPI cards */
    .kpi-card {{
        background: rgba(15, 23, 42, 0.88);
        border: 1px solid rgba(148, 163, 184, 0.22);
        border-left: 4px solid {theme["accent"]};
        border-radius: 14px;
        padding: 16px 18px;
        transition: transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease;
    }}
    .kpi-card:hover {{
        transform: translateY(-2px);
        border-color: {theme["accent"]};
        box-shadow: 0 8px 24px {theme["glow"]};
    }}
    .kpi-label {{
        font-size: 0.82rem;
        color: #94A3B8;
        font-weight: 600;
    }}
    .kpi-value {{
        font-size: 1.8rem;
        font-weight: 800;
        color: #F8FAFC;
        margin-top: 4px;
    }}

    /* Course overview tiles */
    .course-tile {{
        background: linear-gradient(145deg, rgba(15, 23, 42, 0.95), rgba(22, 33, 58, 0.9));
        border: 1px solid rgba(148, 163, 184, 0.24);
        border-top: 3px solid {theme["accent"]};
        border-radius: 14px;
        padding: 16px 18px;
        margin-bottom: 14px;
        color: #F8FAFC;
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }}
    .course-tile:hover {{
        transform: translateY(-3px);
        box-shadow: 0 10px 26px {theme["glow"]};
    }}

    /* Transcript highlight cards */
    .gpa-card {{
        background: linear-gradient(135deg, #6D28D9, #7C3AED);
        border-radius: 16px;
        padding: 20px 24px;
        color: #FFFFFF;
        box-shadow: 0 10px 28px rgba(124, 58, 237, 0.35);
    }}
    .enrolled-card {{
        background: linear-gradient(135deg, #047857, #10B981);
        border-radius: 16px;
        padding: 20px 24px;
        color: #FFFFFF;
        box-shadow: 0 10px 28px rgba(16, 185, 129, 0.32);
    }}

    /* Buttons styling */
    div.stButton > button {{
        border-radius: 10px;
        font-weight: 600;
        transition: all 0.2s ease;
    }}
    div.stButton > button:hover {{
        border-color: {theme["accent"]};
        box-shadow: 0 0 14px {theme["glow"]};
    }}
    </style>
    """,
    unsafe_allow_html=True,
)


# ==============================================================================
# LOAD PERSISTENT DATABASE
# ==============================================================================
data = load_data()
if "students" not in data:
    data["students"] = {}
if "courses" not in data:
    data["courses"] = {}


# ==============================================================================
# SIDEBAR: ROLE SWITCHER & NAVIGATION
# ==============================================================================
with st.sidebar:
    st.markdown("### 🎓 ECU Academic Portal")
    st.caption("Project #11 • Group F3")
    st.markdown(f'<div class="role-banner">{theme["label"]}</div>', unsafe_allow_html=True)

    st.markdown("**MAIN ACCESS ROLES**")
    role_buttons = [
        ("Admin", "🛡️ Admin  •  Full System Control"),
        ("Doctor", "👨‍🏫 Doctor  •  Grades & Transcripts"),
        ("Student", "🎓 Student  •  Personal GPA & CSV"),
    ]
    for r_key, r_text in role_buttons:
        btn_type = "primary" if st.session_state.role == r_key else "secondary"
        if st.button(r_text, key=f"role_btn_{r_key}", use_container_width=True, type=btn_type):
            st.session_state.role = r_key
            st.session_state.menu = ROLE_MENUS[r_key][0]
            st.rerun()

    st.divider()
    st.markdown("**NAVIGATION**")
    for page_name in ROLE_MENUS[st.session_state.role]:
        nav_type = "primary" if st.session_state.menu == page_name else "secondary"
        if st.button(page_name, key=f"nav_{page_name}", use_container_width=True, type=nav_type):
            st.session_state.menu = page_name
            st.rerun()

    st.divider()
    st.caption(
        f"📊 Students: **{len(data['students'])}**  |  📚 Courses: **{len(data['courses'])}**"
    )

menu = st.session_state.menu


# ==============================================================================
# 1. OVERVIEW & STUDENTS (ADMIN)
# ==============================================================================
if menu == "Overview & Students":
    st.header("🏫 Overview & Student Management")

    total_students = len(data["students"])
    total_courses = len(data["courses"])
    total_enrollments = sum(len(s["courses"]) for s in data["students"].values())
    avg_gpa = compute_campus_avg_gpa(data)

    k1, k2, k3, k4 = st.columns(4)
    k1.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Students</div>'
        f'<div class="kpi-value">{total_students}</div></div>',
        unsafe_allow_html=True,
    )
    k2.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Courses</div>'
        f'<div class="kpi-value">{total_courses}</div></div>',
        unsafe_allow_html=True,
    )
    k3.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Total Enrollments</div>'
        f'<div class="kpi-value">{total_enrollments}</div></div>',
        unsafe_allow_html=True,
    )
    k4.markdown(
        f'<div class="kpi-card"><div class="kpi-label">Average Campus GPA</div>'
        f'<div class="kpi-value">{avg_gpa:.2f}</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown("---")

    # Add Single Student
    st.subheader("➕ Add New Student")
    with st.form("add_student_form"):
        s1, s2, s3 = st.columns(3)
        sid = s1.text_input("Student ID (e.g., S101)")
        sname = s2.text_input("Full Name")
        smajor = s3.text_input("Major / Group", value="Computer Science (F3)")
        if st.form_submit_button("✨ Save Student"):
            ok, msg = add_student(data, sid, sname, smajor)
            if ok:
                st.toast(msg, icon="✅")
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    # Bulk Excel Import (.xlsx)
    st.subheader("📥 Bulk Import Students from Excel (.xlsx)")
    uploaded_excel = st.file_uploader(
        "Upload Excel file containing columns: 'ID' (or 'Student ID'), 'Name', and optional 'Major' / 'Group'",
        type=["xlsx"],
    )
    if uploaded_excel is not None:
        try:
            df_excel = pd.read_excel(uploaded_excel, engine="openpyxl")
            df_excel.columns = [str(c).strip() for c in df_excel.columns]
            st.caption(f"Previewing first 15 rows out of {len(df_excel)} total rows:")
            st.dataframe(df_excel.head(15), use_container_width=True)

            id_col = next(
                (c for c in df_excel.columns if c.lower() in ("student id", "id", "student_id")),
                None,
            )
            name_col = next(
                (c for c in df_excel.columns if c.lower() in ("name", "full name", "student name")),
                None,
            )
            major_col = next(
                (c for c in df_excel.columns if c.lower() in ("major", "group", "department", "major / group")),
                None,
            )

            if not id_col or not name_col:
                st.error(
                    "Required columns missing! Make sure your Excel sheet includes "
                    "'ID' (or 'Student ID') and 'Name' (or 'Full Name')."
                )
            else:
                default_major = st.text_input(
                    "Default Major / Group (used if column is missing or blank)",
                    value="Computer Science (F3)",
                    key="excel_default_major",
                )
                if st.button("🚀 Import All Valid Students", type="primary"):
                    added_count = 0
                    skipped_rows = []
                    for idx, row in df_excel.iterrows():
                        raw_id = "" if pd.isna(row[id_col]) else str(row[id_col]).strip()
                        raw_name = "" if pd.isna(row[name_col]) else str(row[name_col]).strip()
                        if raw_id.endswith(".0"):
                            raw_id = raw_id[:-2]
                        raw_major = (
                            str(row[major_col]).strip()
                            if (major_col and not pd.isna(row[major_col]) and str(row[major_col]).strip())
                            else default_major
                        )
                        ok, msg = add_student(data, raw_id, raw_name, raw_major)
                        if ok:
                            added_count += 1
                        else:
                            skipped_rows.append(f"Row {idx + 2} ({raw_id or 'Empty'}): {msg}")

                    if added_count > 0:
                        st.balloons()
                        st.toast(f"Imported {added_count} students!", icon="🎉")
                        st.success(f"Successfully imported {added_count} students.")
                    if skipped_rows:
                        with st.expander(f"⚠️ Skipped {len(skipped_rows)} rows (click to inspect)"):
                            for err in skipped_rows:
                                st.write(f"- {err}")
                    if added_count > 0:
                        st.rerun()
        except Exception as exc:
            st.error(f"Could not read Excel file: {exc}")

    # Live Search & Student Directory
    st.subheader("🔍 Student Directory & Live Search")
    query = st.text_input("Search by Student ID or Name", placeholder="Type ID or name...")
    rows = []
    for s_id, s_info in data["students"].items():
        if not query or query.lower() in s_id.lower() or query.lower() in s_info["name"].lower():
            cur_hrs = get_enrolled_credits(data, s_id)
            max_hrs, status_txt = get_credit_limit(data, s_id)
            rows.append(
                {
                    "Student ID": s_id,
                    "Full Name": s_info["name"],
                    "Major / Group": s_info.get("major", "Computer Science"),
                    "Courses": len(s_info["courses"]),
                    "Credits": f"{cur_hrs} / {max_hrs}",
                    "GPA": f"{calculate_gpa(data, s_id):.2f}",
                    "Academic Status": status_txt,
                }
            )
    if rows:
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    else:
        st.info("No matching students found.")

    # Safe Student Deletion
    if data["students"]:
        st.subheader("🗑️ Delete Student Record")
        with st.form("delete_student_form"):
            del_sid = st.selectbox("Select Student to Delete", list(data["students"].keys()))
            if st.form_submit_button("🗑️ Delete Student"):
                ok, msg = delete_student(data, del_sid)
                if ok:
                    st.toast(msg, icon="🗑️")
                    st.warning(msg)
                    st.rerun()
                else:
                    st.error(msg)


# ==============================================================================
# 2. COURSES & ENROLLMENT (ADMIN — WITH LIVE ACADEMIC RULES)
# ==============================================================================
elif menu == "Courses & Enrollment":
    st.header("📚 Courses & Enrollment")

    if data["courses"]:
        st.subheader("Course Overview Cards")
        course_items = list(data["courses"].items())
        for i in range(0, len(course_items), 3):
            cols = st.columns(3)
            for j, col in enumerate(cols):
                if i + j < len(course_items):
                    c_code, c_info = course_items[i + j]
                    prereq_txt = c_info.get("prerequisite") or "None"
                    seat_count = get_course_enrollment_count(data, c_code)
                    with col:
                        st.markdown(
                            f"""
                            <div class="course-tile">
                                <div style="font-size:0.82rem; opacity:0.88; font-weight:700;">
                                    {c_code} • {c_info['credits']} Credits
                                </div>
                                <div style="font-size:1.15rem; font-weight:800; margin-top:4px;">
                                    {c_info['name']}
                                </div>
                                <div style="font-size:0.78rem; opacity:0.9; margin-top:8px;">
                                    🔗 Prerequisite: <b>{prereq_txt}</b> &nbsp;|&nbsp; 🏫 {seat_count}/{MAX_STUDENTS_PER_COURSE}
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

    st.subheader("➕ Add New Course")
    with st.form("add_course_form"):
        c1, c2, c3, c4 = st.columns(4)
        code = c1.text_input("Course Code (e.g., CSC1100)")
        cname = c2.text_input("Course Name (e.g., Computer Programming I)")
        credits = c3.text_input("Credit Hours (1-6)", value="3")
        prereq_options = ["None"] + list(data["courses"].keys())
        prereq_choice = c4.selectbox("Prerequisite (Optional)", prereq_options)
        if st.form_submit_button("📘 Create Course"):
            prereq_val = None if prereq_choice == "None" else prereq_choice
            ok, msg = add_course(data, code, cname, credits, prereq_val)
            if ok:
                st.toast(msg, icon="📘")
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

    st.subheader("📝 Enroll Student in a Course")
    if data["students"] and data["courses"]:
        with st.container(border=True):
            e1, e2 = st.columns(2)
            sel_student = e1.selectbox(
                "Select Student",
                list(data["students"].keys()),
                format_func=lambda s: f"{s} — {data['students'][s]['name']}",
                key="enroll_student_sel",
            )
            sel_course = e2.selectbox(
                "Select Course",
                list(data["courses"].keys()),
                format_func=lambda c: f"{c} — {data['courses'][c]['name']} ({data['courses'][c]['credits']} hrs)",
                key="enroll_course_sel",
            )

            # Live academic rule preview before clicking Enroll
            cur_credits = get_enrolled_credits(data, sel_student)
            max_credits, status_label = get_credit_limit(data, sel_student)
            course_credits = int(data["courses"][sel_course]["credits"])
            course_count = get_course_enrollment_count(data, sel_course)
            req_prereq = data["courses"][sel_course].get("prerequisite") or "None"

            st.caption(
                f"👤 **Student Load:** {cur_credits} / {max_credits} hrs ({status_label})  |  "
                f"➕ **Course Weight:** +{course_credits} hrs  |  "
                f"🏫 **Capacity:** {course_count} / {MAX_STUDENTS_PER_COURSE} students  |  "
                f"🔗 **Prerequisite:** {req_prereq}"
            )

            if st.button("✅ Enroll Student", type="primary", key="enroll_submit_btn"):
                ok, msg = enroll_student(data, sel_student, sel_course)
                if ok:
                    st.toast(msg, icon="✅")
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

        st.subheader("🚫 Drop Enrolled Course (Locked After Grading)")
        with st.container(border=True):
            d_student = st.selectbox(
                "Select Student to Drop Course",
                list(data["students"].keys()),
                format_func=lambda s: f"{s} — {data['students'][s]['name']}",
                key="drop_student_sel",
            )
            enrolled_list = list(data["students"][d_student]["courses"].keys())
            if enrolled_list:
                d_course = st.selectbox(
                    "Select Enrolled Course",
                    enrolled_list,
                    format_func=lambda c: f"{c} — {data['courses'].get(c, {}).get('name', c)}",
                    key="drop_course_sel",
                )
                current_grade = data["students"][d_student]["courses"][d_course]
                if current_grade is not None:
                    st.warning(f"🔒 **Status:** Graded ({current_grade}) — Drop Locked")
                else:
                    st.info("🔓 **Status:** Not Graded Yet — Eligible to Drop")

                if st.button("🗑️ Drop Course", key="drop_submit_btn"):
                    ok, msg = drop_course(data, d_student, d_course)
                    if ok:
                        st.toast(msg, icon="🗑️")
                        st.warning(msg)
                        st.rerun()
                    else:
                        st.error(msg)
            else:
                st.info("This student is not currently enrolled in any courses.")
    else:
        st.info("Add at least one student and one course to manage enrollments.")


# ==============================================================================
# 3. GRADE ENTRY (ADMIN & DOCTOR)
# ==============================================================================
elif menu == "Grade Entry":
    st.header(f"📝 Grade Entry ({role} Portal)")

    if not data["students"]:
        st.info("No students registered yet.")
    else:
        sel_sid = st.selectbox(
            "Select Student",
            list(data["students"].keys()),
            format_func=lambda s: f"{s} — {data['students'][s]['name']}",
            key="grade_student_sel",
        )
        enrolled_courses = list(data["students"][sel_sid]["courses"].keys())

        if not enrolled_courses:
            st.warning("This student is not enrolled in any courses yet.")
        else:
            with st.container(border=True):
                sel_cid = st.selectbox(
                    "Select Enrolled Course",
                    enrolled_courses,
                    format_func=lambda c: f"{c} — {data['courses'].get(c, {}).get('name', c)}",
                    key="grade_course_sel",
                )
                existing_score = data["students"][sel_sid]["courses"][sel_cid]
                default_val = "" if existing_score is None else str(existing_score)
                raw_score = st.text_input(
                    "Enter Score (0 - 100)",
                    value=default_val,
                    placeholder="e.g., 92.5",
                )

                if st.button("💾 Save Grade", type="primary", key="save_grade_btn"):
                    ok, msg = assign_grade(data, sel_sid, sel_cid, raw_score)
                    if ok:
                        st.toast(msg, icon="💾")
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)


# ==============================================================================
# 4. OFFICIAL STUDENT TRANSCRIPT (ADMIN, DOCTOR & STUDENT)
# ==============================================================================
elif menu == "Student Transcript":
    st.header(f"📄 Official Student Transcript ({role} View)")

    if not data["students"]:
        st.info("No students available to generate a transcript.")
    else:
        t_sid = st.selectbox(
            "Select Student ID",
            list(data["students"].keys()),
            format_func=lambda s: f"{s} — {data['students'][s]['name']}",
            key="transcript_student_sel",
        )
        student = data["students"][t_sid]
        gpa_val = calculate_gpa(data, t_sid)
        cur_hrs = get_enrolled_credits(data, t_sid)
        max_hrs, status_label = get_credit_limit(data, t_sid)

        st.markdown(
            f"**Student Name:** {student['name']} &nbsp;|&nbsp; "
            f"**ID:** `{t_sid}` &nbsp;|&nbsp; "
            f"**Major:** {student.get('major', 'Computer Science')} &nbsp;|&nbsp; "
            f"**Load:** {cur_hrs}/{max_hrs} hrs ({status_label})"
        )

        c_gpa, c_cnt = st.columns(2)
        c_gpa.markdown(
            f'<div class="gpa-card"><div style="font-size:0.9rem; opacity:0.9;">Cumulative GPA</div>'
            f'<div style="font-size:2.3rem; font-weight:800; margin-top:6px;">{gpa_val:.2f} / 4.00</div></div>',
            unsafe_allow_html=True,
        )
        c_cnt.markdown(
            f'<div class="enrolled-card"><div style="font-size:0.9rem; opacity:0.9;">Enrolled Courses</div>'
            f'<div style="font-size:2.3rem; font-weight:800; margin-top:6px;">{len(student["courses"])}</div></div>',
            unsafe_allow_html=True,
        )

        st.markdown("")
        transcript_rows = []
        chart_data = {}

        for c_code, score in student["courses"].items():
            c_info = data["courses"].get(c_code, {"name": c_code, "credits": 3})
            if score is None:
                score_disp, letter, pts_disp = "N/A", "N/A", "N/A"
            else:
                letter, pts = score_to_grade_points(float(score))
                score_disp = round(float(score), 2)
                pts_disp = pts
                chart_data[c_code] = score_disp

            transcript_rows.append(
                {
                    "Course Code": c_code,
                    "Course Name": c_info["name"],
                    "Credits": c_info["credits"],
                    "Score": score_disp,
                    "Grade": letter,
                    "Points": pts_disp,
                }
            )

        if transcript_rows:
            df_transcript = pd.DataFrame(transcript_rows)
            st.dataframe(df_transcript, use_container_width=True)

            if chart_data:
                st.subheader("📊 Course Performance Chart")
                df_chart = pd.DataFrame(
                    {"Score": list(chart_data.values())},
                    index=list(chart_data.keys()),
                )
                st.bar_chart(df_chart)

            csv_bytes = build_safe_csv(df_transcript)
            st.download_button(
                label="⬇️ Download Transcript (CSV)",
                data=csv_bytes,
                file_name=f"transcript_{t_sid}.csv",
                mime="text/csv",
            )
        else:
            st.info("No courses enrolled yet for this student.")
