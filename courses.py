from data_handler import save_data

try:
    from grades import calculate_gpa
except ImportError:
    calculate_gpa = None

MAX_CREDITS_REGULAR = 17
MAX_CREDITS_PROBATION = 12
MAX_STUDENTS_PER_COURSE = 4000
PASSING_SCORE = 60.0


def _score_to_points(score: float) -> float:
    if score >= 90:
        return 4.0
    elif score >= 85:
        return 3.5
    elif score >= 80:
        return 3.0
    elif score >= 75:
        return 2.5
    elif score >= 70:
        return 2.0
    elif score >= 65:
        return 1.5
    elif score >= 60:
        return 1.0
    return 0.0


def _safe_gpa(data, student_id) -> float:
    """Safely computes GPA regardless of grades.py signature."""
    if calculate_gpa is not None:
        try:
            return float(calculate_gpa(data, student_id))
        except TypeError:
            pass

    student_courses = data["students"][student_id].get("courses", {})
    total_points = 0.0
    total_credits = 0
    for c_code, score in student_courses.items():
        if score is not None:
            credits = int(data["courses"].get(c_code, {}).get("credits", 3))
            total_points += _score_to_points(float(score)) * credits
            total_credits += credits
    return round(total_points / total_credits, 2) if total_credits > 0 else 0.0


def add_course(data, course_code, course_name, credits, prerequisite=None):
    """Adds a new course with optional prerequisite course code."""
    code = str(course_code).strip().upper()
    name = str(course_name).strip()
    prereq = str(prerequisite).strip().upper() if prerequisite else None

    if not code or not name:
        return False, "Course code and course name are required."
    if code in data["courses"]:
        return False, f"Course {code} already exists."
    try:
        credit_val = int(credits)
        if credit_val < 1 or credit_val > 6:
            return False, "Credit hours must be between 1 and 6."
    except ValueError:
        return False, "Credit hours must be a valid integer."

    if prereq and prereq == code:
        return False, "A course cannot be its own prerequisite."
    if prereq and prereq not in data["courses"]:
        return False, f"Prerequisite course '{prereq}' does not exist."

    data["courses"][code] = {
        "name": name,
        "credits": credit_val,
        "prerequisite": prereq,
    }
    save_data(data)
    prereq_msg = f" (Prerequisite: {prereq})" if prereq else ""
    return True, f"Course {code} - {name} added successfully{prereq_msg}."


def get_credit_limit(data, student_id):
    """Determines max allowed credit hours based on student's GPA and graded history."""
    student_courses = data["students"][student_id]["courses"]
    has_graded_courses = any(score is not None for score in student_courses.values())
    gpa = _safe_gpa(data, student_id)

    if not has_graded_courses:
        return MAX_CREDITS_REGULAR, "Regular (New Student)"
    if gpa < 2.0:
        return MAX_CREDITS_PROBATION, f"Academic Probation (GPA: {gpa:.2f} < 2.00)"
    return MAX_CREDITS_REGULAR, f"Regular (GPA: {gpa:.2f})"


def get_enrolled_credits(data, student_id):
    """Sums the credit hours of all courses currently enrolled by the student."""
    total = 0
    for c_code in data["students"][student_id]["courses"]:
        if c_code in data["courses"]:
            total += int(data["courses"][c_code]["credits"])
    return total


def get_course_enrollment_count(data, course_code):
    """Counts how many students are currently enrolled in a specific course."""
    return sum(
        1
        for s_info in data["students"].values()
        if course_code in s_info["courses"]
    )


def check_prerequisite(data, student_id, course_code):
    """Checks if the student has passed the required prerequisite course."""
    prereq = data["courses"][course_code].get("prerequisite")
    if not prereq:
        return True, None

    student_courses = data["students"][student_id]["courses"]
    if prereq not in student_courses:
        return (
            False,
            f"Prerequisite missing! Student must complete {prereq} before enrolling in {course_code}.",
        )

    score = student_courses[prereq]
    if score is None:
        return False, f"Prerequisite pending! No grade recorded yet for {prereq}."
    if float(score) < PASSING_SCORE:
        return (
            False,
            f"Prerequisite not passed! Student scored {score} in {prereq} (Minimum passing score: {PASSING_SCORE}).",
        )

    return True, None


def enroll_student(data, student_id, course_code):
    if student_id not in data["students"]:
        return False, "Student ID not found."
    if course_code not in data["courses"]:
        return False, "Course code not found."
    if course_code in data["students"][student_id]["courses"]:
        return False, f"Student is already enrolled in {course_code}."

    # Rule 1: Prerequisite Check
    ok_prereq, prereq_err = check_prerequisite(data, student_id, course_code)
    if not ok_prereq:
        return False, prereq_err

    # Rule 2: Course Capacity Check (Max 4000 students)
    current_count = get_course_enrollment_count(data, course_code)
    if current_count >= MAX_STUDENTS_PER_COURSE:
        return (
            False,
            f"Course {course_code} is full! Maximum capacity ({MAX_STUDENTS_PER_COURSE} students) reached.",
        )

    # Rule 3 & 4: Credit Hour Limit Check (17 regular / 12 if GPA < 2.0)
    current_credits = get_enrolled_credits(data, student_id)
    course_credits = int(data["courses"][course_code]["credits"])
    max_credits, status_label = get_credit_limit(data, student_id)

    if current_credits + course_credits > max_credits:
        return (
            False,
            f"Credit limit exceeded! Status: {status_label}. "
            f"Current: {current_credits} hrs + {course_credits} hrs = {current_credits + course_credits} hrs "
            f"(Max allowed: {max_credits} hrs).",
        )

    data["students"][student_id]["courses"][course_code] = None
    save_data(data)
    return (
        True,
        f"Enrolled in {course_code} ({course_credits} hrs). Total: {current_credits + course_credits}/{max_credits} hrs.",
    )


def drop_course(data, student_id, course_code):
    """Allows dropping a course only if no grade has been recorded yet."""
    if student_id not in data["students"]:
        return False, "Student ID not found."
    student_courses = data["students"][student_id]["courses"]
    if course_code not in student_courses:
        return False, f"Student is not enrolled in {course_code}."

    # Rule 5: Prevent dropping after a grade is assigned
    if student_courses[course_code] is not None:
        return (
            False,
            f"Drop locked! Cannot drop {course_code} because a grade ({student_courses[course_code]}) has already been recorded.",
        )

    del student_courses[course_code]
    save_data(data)
    return True, f"Successfully dropped {course_code} for student {student_id}."
