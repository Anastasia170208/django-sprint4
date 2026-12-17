from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post, User


POSTS_PER_PAGE = 10


def public_post_filter():
    """Условия видимости публикации для посетителей."""
    return Q(
        is_published=True,
        pub_date__lte=timezone.now(),
        category__is_published=True,
    )


def paginate_posts(request, posts):
    """Подготавливает страницу списка публикаций."""
    posts = posts.select_related('author', 'location', 'category').annotate(
        comment_count=Count('comments')
    ).order_by('-pub_date', '-pk')
    page_number = request.GET.get('page')
    return Paginator(posts, POSTS_PER_PAGE).get_page(page_number)


def index(request):
    """Показывает опубликованные записи."""
    posts = Post.objects.filter(public_post_filter())
    return render(request, 'blog/index.html', {
        'page_obj': paginate_posts(request, posts),
    })


def category_posts(request, category_slug):
    """Показывает публикации выбранной категории."""
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    posts = category.posts.filter(public_post_filter())
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': paginate_posts(request, posts),
    })


def profile(request, username):
    """Показывает профиль и доступные посетителю записи."""
    owner = get_object_or_404(User, username=username)
    posts = owner.posts.all()
    if owner != request.user:
        posts = posts.filter(public_post_filter())
    return render(request, 'blog/profile.html', {
        'profile': owner,
        'page_obj': paginate_posts(request, posts),
    })


@login_required
@require_http_methods(['GET', 'POST'])
def edit_profile(request):
    """Обновляет данные текущего пользователя."""
    data = request.POST if request.method == 'POST' else None
    form = ProfileForm(data, instance=request.user)
    if form.is_valid():
        owner = form.save()
        return redirect('blog:profile', username=owner.username)
    return render(request, 'blog/user.html', {'form': form})


def get_visible_post(request, post_id):
    """Находит публикацию, доступную текущему посетителю."""
    visibility = public_post_filter()
    if request.user.is_authenticated:
        visibility |= Q(author=request.user)
    posts = Post.objects.select_related('author', 'location', 'category')
    return get_object_or_404(posts.filter(visibility), pk=post_id)


def render_post(request, post, form):
    """Отображает запись, форму и список комментариев."""
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    })


def post_detail(request, id):
    """Показывает отдельную запись."""
    post = get_visible_post(request, id)
    return render_post(request, post, CommentForm())


@require_http_methods(['GET', 'POST'])
def edit_post(request, post_id):
    """Позволяет автору изменить запись."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', id=post_id)
    return save_post(request, post)


@login_required
@require_http_methods(['GET', 'POST'])
def create_post(request):
    """Позволяет пользователю создать запись."""
    return save_post(request, Post(author=request.user))


def save_post(request, post):
    """Обрабатывает общую форму создания и редактирования."""
    creating = post.pk is None
    submitted = request.method == 'POST'
    form = PostForm(
        request.POST if submitted else None,
        request.FILES if submitted else None,
        instance=post,
    )
    if form.is_valid():
        post = form.save()
        if creating:
            return redirect('blog:profile', username=request.user.username)
        return redirect('blog:post_detail', id=post.pk)
    return render(request, 'blog/create.html', {'form': form})


@login_required
@require_http_methods(['GET', 'POST'])
def delete_post(request, post_id):
    """Подтверждает удаление записи её автором."""
    post = get_object_or_404(Post, pk=post_id)
    if post.author_id != request.user.pk:
        return redirect('blog:post_detail', id=post_id)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, 'blog/create.html', {
        'form': PostForm(instance=post),
    })


@login_required
@require_POST
def add_comment(request, post_id):
    """Добавляет комментарий к доступной записи."""
    post = get_visible_post(request, post_id)
    comment = Comment(post=post, author=request.user)
    form = CommentForm(request.POST, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', id=post_id)
    return render_post(request, post, form)


@login_required
@require_http_methods(['GET', 'POST'])
def edit_comment(request, post_id, comment_id):
    """Позволяет автору отредактировать комментарий."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', id=post_id)
    data = request.POST if request.method == 'POST' else None
    form = CommentForm(data, instance=comment)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', id=post_id)
    return render(request, 'blog/comment.html', {
        'form': form,
        'comment': comment,
    })


@login_required
@require_http_methods(['GET', 'POST'])
def delete_comment(request, post_id, comment_id):
    """Подтверждает удаление комментария его автором."""
    comment = get_object_or_404(Comment, pk=comment_id, post_id=post_id)
    if comment.author_id != request.user.pk:
        return redirect('blog:post_detail', id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', id=post_id)
    return render(request, 'blog/comment.html', {'comment': comment})
