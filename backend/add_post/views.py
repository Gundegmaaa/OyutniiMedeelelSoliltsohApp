from django.db import IntegrityError
from django.db.models import Count, Q
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import date, time
from rest_framework.decorators import (
    authentication_classes,
    api_view,
    parser_classes,
    permission_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.response import Response
from rest_framework import status

from login.models import TblUser

from .models import CalendarEvent, LessonSchedule, Post, PostReaction, PrivateMessage
from .serializers import PostSerializer
from login.models import role_for_student
from login.security import csrf_rejection


def _session_user(request):
    st_code = request.session.get('st_code')
    if not st_code:
        return None
    return TblUser.objects.filter(st_code=st_code).first()


def _session_role(request):
    admin_id = request.session.get('admin_user_id')
    if admin_id and get_user_model().objects.filter(
        pk=admin_id, is_active=True, is_superuser=True
    ).exists():
        return 'admin'
    st_code = request.session.get('st_code')
    if not st_code or not TblUser.objects.filter(st_code=st_code).exists():
        return None
    return role_for_student(st_code)


def _calendar_payload(event):
    return {
        'id': str(event.pk),
        'title': event.title,
        'date': event.date.isoformat(),
        'type': event.event_type,
        'notes': event.notes,
        'minutes': event.minutes,
    }


def _calendar_values(data, partial=False):
    values = {}
    if not partial or 'title' in data:
        title = data.get('title')
        if not isinstance(title, str) or not title.strip():
            return None, 'Гарчиг оруулна уу.'
        values['title'] = title.strip()[:255]
    if not partial or 'date' in data:
        try:
            values['date'] = date.fromisoformat(data.get('date', ''))
        except (TypeError, ValueError):
            return None, 'Огноог YYYY-MM-DD хэлбэрээр оруулна уу.'
    if not partial or 'type' in data:
        event_type = data.get('type')
        allowed = {item[0] for item in CalendarEvent.EVENT_TYPES}
        if event_type not in allowed:
            return None, 'Хуваарийн төрлийг сонгоно уу.'
        values['event_type'] = event_type
    if not partial or 'notes' in data:
        notes = data.get('notes', '')
        if not isinstance(notes, str):
            return None, 'Тайлбар текст байх ёстой.'
        values['notes'] = notes
    if not partial or 'minutes' in data:
        minutes = data.get('minutes')
        if minutes in ('', None):
            values['minutes'] = None
        elif isinstance(minutes, int) and 0 <= minutes <= 1439:
            values['minutes'] = minutes
        else:
            return None, 'Цаг 0-1439 минутын хооронд байна.'
    return values, None


@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def calendar_events(request):
    if request.method == 'GET':
        viewer = _session_user(request)
        role = _session_role(request)
        events = CalendarEvent.objects.all()
        if role not in {'teacher', 'admin'}:
            if viewer is None:
                return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
            events = events.filter(~Q(event_type='task') | Q(created_by=viewer.st_code))
        result = []
        for event in events:
            payload = _calendar_payload(event)
            payload['can_manage'] = role in {'teacher', 'admin'} or bool(viewer and event.created_by == viewer.st_code)
            result.append(payload)
        return Response(result)
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    role = _session_role(request)
    viewer = _session_user(request)
    if role not in {'teacher', 'admin'} and viewer is None:
        return Response({'message': 'Хуваарь засах эрх шаардлагатай.'}, status=403)
    values, error = _calendar_values(request.data)
    if error:
        return Response({'message': error}, status=400)
    if role not in {'teacher', 'admin'} and values['event_type'] != 'task':
        return Response({'message': 'Зөвхөн өөрийн хийх зүйл нэмнэ.'}, status=403)
    values['created_by'] = viewer.st_code if viewer else request.session.get('st_code', 'admin')
    event = CalendarEvent.objects.create(**values)
    payload = _calendar_payload(event)
    payload['can_manage'] = True
    return Response(payload, status=201)


@api_view(['PATCH', 'PUT', 'DELETE'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def calendar_event_detail(request, event_id):
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    role = _session_role(request)
    viewer = _session_user(request)
    event = CalendarEvent.objects.filter(pk=event_id).first()
    if event is None:
        return Response({'message': 'Хуваарь олдсонгүй.'}, status=404)
    if role not in {'teacher', 'admin'} and (viewer is None or event.created_by != viewer.st_code or event.event_type != 'task'):
        return Response({'message': 'Энэ тэмдэглэлийг засах эрхгүй.'}, status=403)
    if request.method == 'DELETE':
        event.delete()
        return Response(status=204)
    values, error = _calendar_values(request.data, partial=request.method == 'PATCH')
    if error:
        return Response({'message': error}, status=400)
    if role not in {'teacher', 'admin'} and values.get('event_type', event.event_type) != 'task':
        return Response({'message': 'Өөрийн хийх зүйлийн төрлийг өөрчилж болно.'}, status=403)
    for key, value in values.items():
        setattr(event, key, value)
    event.save()
    payload = _calendar_payload(event)
    payload['can_manage'] = True
    return Response(payload)


def _lesson_payload(lesson):
    return {
        'id': lesson.pk,
        'course': lesson.course,
        'weekday': lesson.weekday,
        'time': lesson.start_time.strftime('%H:%M'),
        'subject': lesson.subject,
        'room': lesson.room,
    }


def _lesson_values(data, partial=False):
    values = {}
    if not partial or 'course' in data:
        course = data.get('course', 1)
        if not isinstance(course, int) or not 1 <= course <= 4:
            return None, 'Курс 1–4-ийн хооронд байна.'
        values['course'] = course
    if not partial or 'weekday' in data:
        weekday = data.get('weekday')
        if not isinstance(weekday, int) or weekday < 0 or weekday > 6:
            return None, 'Гарагийн утга 0-6 байна.'
        values['weekday'] = weekday
    if not partial or 'time' in data:
        try:
            values['start_time'] = time.fromisoformat(data.get('time', ''))
        except (TypeError, ValueError):
            return None, 'Цагийг HH:MM хэлбэрээр оруулна уу.'
    if not partial or 'subject' in data:
        subject = data.get('subject')
        if not isinstance(subject, str) or not subject.strip():
            return None, 'Хичээлийн нэр оруулна уу.'
        values['subject'] = subject.strip()[:255]
    if not partial or 'room' in data:
        room = data.get('room', '')
        if not isinstance(room, str):
            return None, 'Өрөөний дугаар текст байна.'
        values['room'] = room.strip()[:64]
    return values, None


@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def lesson_schedules(request):
    if request.method == 'GET':
        viewer = _session_user(request)
        role = _session_role(request)
        lessons = LessonSchedule.objects.all()
        if role not in {'teacher', 'admin'}:
            if viewer is None:
                return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
            if viewer.course_id is None:
                lessons = lessons.none()
            else:
                lessons = lessons.filter(course=viewer.course_id)
        return Response([_lesson_payload(lesson) for lesson in lessons])
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    if _session_role(request) not in {'teacher', 'admin'}:
        return Response({'message': 'Хуваарь засах эрх шаардлагатай.'}, status=403)
    values, error = _lesson_values(request.data)
    if error:
        return Response({'message': error}, status=400)
    lesson = LessonSchedule.objects.create(**values)
    return Response(_lesson_payload(lesson), status=201)


@api_view(['PATCH', 'PUT', 'DELETE'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def lesson_schedule_detail(request, lesson_id):
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    if _session_role(request) not in {'teacher', 'admin'}:
        return Response({'message': 'Хуваарь засах эрх шаардлагатай.'}, status=403)
    lesson = LessonSchedule.objects.filter(pk=lesson_id).first()
    if lesson is None:
        return Response({'message': 'Хичээлийн хуваарь олдсонгүй.'}, status=404)
    if request.method == 'DELETE':
        lesson.delete()
        return Response(status=204)
    values, error = _lesson_values(request.data, partial=request.method == 'PATCH')
    if error:
        return Response({'message': error}, status=400)
    for key, value in values.items():
        setattr(lesson, key, value)
    lesson.save()
    return Response(_lesson_payload(lesson))


def _person(user):
    if user is None:
        return None
    name = f'{user.user_lastname or ""} {user.user_firstname or ""}'.strip()
    return {
        'name': name or 'Оюутан',
        'first_name': user.user_firstname or '',
        'course': user.course_id,
    }


def _chat_person(user, fallback_code):
    if user is None:
        return {'name': fallback_code, 'avatar_url': None}
    return {
        'name': f'{user.user_lastname or ""} {user.user_firstname or ""}'.strip() or fallback_code,
        'avatar_url': user.pro_index or None,
    }


def _post_payload(post, request, viewer, authors, liked_ids, like_count):
    data = PostSerializer(post, context={'request': request}).data
    data['audience_courses'] = post.audience_list
    author = _person(authors.get(post.author_code))
    if author is None and post.author_code.startswith('admin:'):
        author = {'name': 'Сургалтын алба', 'first_name': 'Сургалтын алба', 'course': None}
    data['author'] = author
    data['author_code'] = post.author_code
    data['is_mine'] = bool(viewer and post.author_code == viewer.st_code)
    data['like_count'] = like_count
    data['liked'] = post.id in liked_ids
    return data


@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser])
def private_messages(request, recipient_code):
    sender = _session_user(request)
    if sender is None:
        return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
    recipient = TblUser.objects.filter(st_code=recipient_code).first()
    if recipient is None or recipient.st_code == sender.st_code:
        return Response({'message': 'Хэрэглэгч олдсонгүй.'}, status=404)
    if request.method == 'GET':
        PrivateMessage.objects.filter(
            sender_code=recipient.st_code,
            recipient_code=sender.st_code,
            read_at__isnull=True,
        ).update(read_at=timezone.now())
        messages = PrivateMessage.objects.filter(
            Q(sender_code=sender.st_code, recipient_code=recipient.st_code)
            | Q(sender_code=recipient.st_code, recipient_code=sender.st_code)
        )
        people = {
            user.st_code: _chat_person(user, user.st_code)
            for user in (sender, recipient)
        }
        return Response([{
            'id': item.pk, 'body': item.body,
            'sender_code': item.sender_code,
            'sender_name': people[item.sender_code]['name'],
            'sender_avatar_url': people[item.sender_code]['avatar_url'],
            'created_at': item.created_at.isoformat(),
            'read_at': item.read_at.isoformat() if item.read_at else None,
        } for item in messages])
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    body = request.data.get('body')
    if not isinstance(body, str) or not body.strip() or len(body.strip()) > 2000:
        return Response({'message': 'Зурвас 1–2000 тэмдэгт байна.'}, status=400)
    item = PrivateMessage.objects.create(
        sender_code=sender.st_code,
        recipient_code=recipient.st_code,
        body=body.strip(),
    )
    return Response({
        'id': item.pk, 'body': item.body,
        'sender_code': item.sender_code,
        'created_at': item.created_at.isoformat(),
        'read_at': None,
    }, status=201)


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def message_conversations(request):
    viewer = _session_user(request)
    if viewer is None:
        return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
    messages = PrivateMessage.objects.filter(
        Q(sender_code=viewer.st_code) | Q(recipient_code=viewer.st_code)
    ).order_by('-created_at')
    other_codes = set()
    for message in messages:
        other_codes.add(
            message.recipient_code if message.sender_code == viewer.st_code
            else message.sender_code
        )
    users = {
        user.st_code: user
        for user in TblUser.objects.filter(st_code__in=other_codes)
    }
    conversations = []
    for code in other_codes:
        latest = messages.filter(
            Q(sender_code=viewer.st_code, recipient_code=code)
            | Q(sender_code=code, recipient_code=viewer.st_code)
        ).first()
        if latest is None:
            continue
        person = users.get(code)
        profile = _chat_person(person, code)
        conversations.append({
            'student_code': code,
            'name': profile['name'],
            'avatar_url': profile['avatar_url'],
            'course': person.course_id if person else None,
            'last_message': latest.body,
            'last_sender_code': latest.sender_code,
            'last_at': latest.created_at.isoformat(),
            'unread_count': PrivateMessage.objects.filter(
                sender_code=code,
                recipient_code=viewer.st_code,
                read_at__isnull=True,
            ).count(),
        })
    conversations.sort(key=lambda item: item['last_at'], reverse=True)
    return Response(conversations)


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def student_directory(request):
    viewer = _session_user(request)
    if viewer is None:
        return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
    students = TblUser.objects.exclude(st_code=viewer.st_code).order_by(
        'user_lastname', 'user_firstname'
    )
    return Response([{
        'student_code': student.st_code,
        'name': f'{student.user_lastname} {student.user_firstname}'.strip(),
        'course': student.course_id,
    } for student in students if role_for_student(student.st_code) == 'student'])


def _visible_to(post, viewer, role=None):
    if role in {'teacher', 'admin'}:
        return True
    audience = post.audience_list
    if not audience:
        return True
    if viewer is None:
        return False
    if post.author_code == viewer.st_code:
        return True
    return viewer.course_id in audience


def _visible_post_or_error(request, post_id):
    """Returns (viewer, post, None) or (None, None, error response)."""
    viewer = _session_user(request)
    if viewer is None:
        return None, None, Response(
            {'message': 'Нэвтрэх шаардлагатай.'},
            status=status.HTTP_401_UNAUTHORIZED,
        )
    post = Post.objects.filter(pk=post_id).first()
    if post is None or not _visible_to(post, viewer):
        return None, None, Response(
            {'message': 'Зар олдсонгүй.'},
            status=status.HTTP_404_NOT_FOUND,
        )
    return viewer, post, None


@api_view(['GET', 'POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser])
def add_post(request):
    viewer = _session_user(request)

    if request.method == 'GET':
        role = _session_role(request)
        posts = [
            post
            for post in Post.objects.annotate(
                like_count=Count('reactions')
            ).order_by('-created_at')
            if _visible_to(post, viewer, role)
        ]
        authors = {
            user.st_code: user
            for user in TblUser.objects.filter(
                st_code__in={p.author_code for p in posts if p.author_code}
            )
        }
        liked_ids = set()
        if viewer is not None:
            liked_ids = set(
                PostReaction.objects.filter(
                    st_code=viewer.st_code,
                    post__in=posts,
                ).values_list('post_id', flat=True)
            )
        return Response([
            _post_payload(
                post, request, viewer, authors, liked_ids, post.like_count
            )
            for post in posts
        ])

    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    role = _session_role(request)
    if role is None:
        return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
    if role not in {'teacher', 'admin'} and request.data.get('post_type') == 'teacher':
        return Response({'message': 'Зөвхөн багш, сургалтын алба зарлал нийтэлнэ.'}, status=403)

    serializer = PostSerializer(data=request.data)

    if serializer.is_valid():
        author_code = request.session.get('st_code')
        if not author_code:
            author_code = f"admin:{request.session.get('admin_user_id')}"
        post = serializer.save(
            author_code=author_code
        )
        authors = {viewer.st_code: viewer} if viewer else {}

        return Response(
            {
                'message': 'Пост амжилттай нэмэгдлээ.',
                'data': _post_payload(
                    post, request, viewer, authors, set(), 0
                ),
            },
            status=status.HTTP_201_CREATED
        )

    return Response(
        {
            'message': 'Мэдээлэл буруу байна.',
            'errors': serializer.errors
        },
        status=status.HTTP_400_BAD_REQUEST
    )


@api_view(['PATCH', 'PUT', 'DELETE'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([MultiPartParser, FormParser, JSONParser])
def post_detail(request, post_id):
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    role = _session_role(request)
    post = Post.objects.filter(pk=post_id).first()
    if post is None:
        return Response({'message': 'Зар олдсонгүй.'}, status=404)
    st_code = request.session.get('st_code')
    actor_code = st_code or (
        f"admin:{request.session.get('admin_user_id')}"
        if request.session.get('admin_user_id') else None
    )
    if role is None:
        return Response({'message': 'Нэвтрэх шаардлагатай.'}, status=401)
    if role not in {'teacher', 'admin'} and post.author_code != actor_code:
        return Response({'message': 'Энэ зарыг өөрчлөх эрхгүй.'}, status=403)
    if (
        role not in {'teacher', 'admin'}
        and request.data.get('post_type', post.post_type) == 'teacher'
    ):
        return Response({'message': 'Багшийн зарлалыг засах эрхгүй.'}, status=403)
    if request.method == 'DELETE':
        post.delete()
        return Response(status=204)

    serializer = PostSerializer(
        post,
        data=request.data,
        partial=request.method == 'PATCH',
        context={'request': request},
    )
    if not serializer.is_valid():
        return Response(
            {'message': 'Зарын мэдээлэл буруу байна.', 'errors': serializer.errors},
            status=400,
        )
    serializer.save()
    return Response({'message': 'Зар шинэчлэгдлээ.', 'data': serializer.data})


@api_view(['POST'])
@authentication_classes([])
@permission_classes([AllowAny])
@parser_classes([JSONParser, FormParser])
def toggle_like(request, post_id):
    """Adds the signed-in student's reaction, or removes it if present."""
    csrf_error = csrf_rejection(request)
    if csrf_error:
        return csrf_error
    viewer, post, error = _visible_post_or_error(request, post_id)
    if error is not None:
        return error
    deleted, _ = PostReaction.objects.filter(
        post=post, st_code=viewer.st_code
    ).delete()
    liked = not deleted
    if liked:
        try:
            PostReaction.objects.create(post=post, st_code=viewer.st_code)
        except IntegrityError:
            pass  # A parallel request already recorded the reaction.
    return Response({
        'liked': liked,
        'like_count': post.reactions.count(),
    })


@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def post_likes(request, post_id):
    """Lists who reacted to a post, newest first."""
    viewer, post, error = _visible_post_or_error(request, post_id)
    if error is not None:
        return error
    codes = list(
        post.reactions.order_by('-created_at').values_list(
            'st_code', flat=True
        )
    )
    users = {
        user.st_code: user
        for user in TblUser.objects.filter(st_code__in=codes)
    }
    return Response({
        'like_count': len(codes),
        'people': [
            _person(users[code]) for code in codes if code in users
        ],
    })
