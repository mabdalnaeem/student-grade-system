from data_handler import save_data
from grades import calculate_gpa

MAX_CREDITS_REGULAR = 17
MAX_CREDITS_PROBATION = 12
MAX_STUDENTS_PER_COURSE = 4000

def get_credit_limit(data, student_id):
    """Determines max allowed credit hours based on student's GPA and graded history."""
    student_courses = data["students"][student_id]["courses"]
    has_graded_courses = any(score is not None for score in student_courses.values())
    gpa = calculate_gpa(data, student_id)

    # New students (no grades yet) get the regular limit of 17 credits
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
        1 for s_info in data["students"].values()
        if course_code in s_info["courses"]
    )

def enroll_student(data, student_id, course_code):
    if student_id not in data["students"]:
        return False, "Student ID not found."
    if course_code not in data["courses"]:
        return False, "Course code not found."
    if course_code in data["students"][student_id]["courses"]:
        return False, f"Student is already enrolled in {course_code}."

    # Rule 1: Course Capacity Check (Max 4000 students)
    current_count = get_course_enrollment_count(data, course_code)
    if current_count >= MAX_STUDENTS_PER_COURSE:
        return False, f"Course {course_code} is full! Maximum capacity ({MAX_STUDENTS_PER_COURSE} students) reached."

    # Rule 2 & 3: Credit Hour Limit Check (17 regular / 12 if GPA < 2.0)
    current_credits = get_enrolled_credits(data, student_id)
    course_credits = int(data["courses"][course_code]["credits"])
    max_credits, status_label = get_credit_limit(data, student_id)

    if current_credits + course_credits > max_credits:
        return (
            False,
            f"Credit limit exceeded! Status: {status_label}. "
            f"Current: {current_credits} hrs + {course_credits} hrs = {current_credits + course_credits} hrs "
            f"(Max allowed: {max_credits} hrs)."
        )

    # Enroll if all academic rules pass
    data["students"][student_id]["courses"][course_code] = None
    save_data(data)
    return True, f"Enrolled in {course_code} ({course_credits} hrs). Total: {current_credits + course_credits}/{max_credits} hrs."
