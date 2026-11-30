from fastapi import APIRouter

from app.api.v1 import (
    admin_comments,
    admin_course_status,
    admin_dashboard,
    auth,
    categories,
    course_audits,
    course_comments,
    course_ratings,
    courses,
    curriculum,
    files,
    health,
    learner_statistics,
    learning_assist,
    learning_sessions,
    management_comments,
    management_courses,
    management_dashboard,
    me_learning,
    progress,
    quizzes,
    statistics,
    statistics_courses,
    users,
    video_stream,
    video_uploads,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(admin_course_status.router)
api_router.include_router(admin_dashboard.router)
api_router.include_router(admin_comments.router)
api_router.include_router(users.router)
api_router.include_router(categories.router)
api_router.include_router(course_ratings.router)
api_router.include_router(course_comments.router)
api_router.include_router(course_audits.router)
api_router.include_router(courses.router)
api_router.include_router(learning_assist.router)
api_router.include_router(learning_sessions.router)
api_router.include_router(learner_statistics.router)
api_router.include_router(files.router)
api_router.include_router(curriculum.router)
api_router.include_router(management_dashboard.router)
api_router.include_router(management_courses.router)
api_router.include_router(management_comments.router)
api_router.include_router(me_learning.router)
api_router.include_router(progress.router)
api_router.include_router(quizzes.router)
api_router.include_router(statistics.router)
api_router.include_router(statistics_courses.router)
api_router.include_router(video_stream.router)
api_router.include_router(video_uploads.router)
