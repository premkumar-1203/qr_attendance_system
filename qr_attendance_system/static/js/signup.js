// Show the class dropdown for students and the registration code for teachers
const roleRadios = document.querySelectorAll('input[name="role"]');
const studentFields = document.getElementById("studentFields");
const teacherFields = document.getElementById("teacherFields");
const classSelect = document.getElementById("class_id");
const teacherCode = document.getElementById("teacher_code");

function syncRole() {
  const role = document.querySelector('input[name="role"]:checked').value;
  studentFields.hidden = role !== "student";
  teacherFields.hidden = role !== "teacher";
  classSelect.required = role === "student";
  teacherCode.required = role === "teacher";
}
roleRadios.forEach(r => r.addEventListener("change", syncRole));
syncRole();
