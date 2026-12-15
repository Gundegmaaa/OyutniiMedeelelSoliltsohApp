class LessonSchedule {
  const LessonSchedule({
    required this.id,
    required this.weekday,
    required this.time,
    required this.subject,
    required this.room,
    this.course = 1,
  });

  final String id;
  final int weekday;
  final String time;
  final String subject;
  final String room;
  final int course;

  factory LessonSchedule.fromJson(Map<String, dynamic> json) => LessonSchedule(
    id: json['id'].toString(),
    weekday: json['weekday'] as int,
    time: json['time'] as String,
    subject: json['subject'] as String,
    room: json['room'] as String? ?? '',
    course: json['course'] as int? ?? 1,
  );

  Map<String, Object?> toJson() => {
    'weekday': weekday,
    'time': time,
    'subject': subject,
    'room': room,
    'course': course,
  };
}
