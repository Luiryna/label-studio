"""This file and its contents are licensed under the Apache License 2.0. Please see the included NOTICE for copyright information and LICENSE for a copy of the license."""

from core.version import get_short_version
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, render
from projects.models import Project


@login_required
def task_page(request, pk):
    get_object_or_404(Project.objects.for_user(request.user), pk=pk)
    if request.user.is_annotator and request.resolver_match.url_name in {'project-import', 'project-export'}:
        raise PermissionDenied
    response = {'version': get_short_version()}
    return render(request, 'base.html', response)
