from core.middleware import enforce_csrf_checks
from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_http_methods
from organizations.models import OrganizationMember
from organizations.roles import OrganizationRole
from projects.models import Project, ProjectMember


class ProjectChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, project):
        return project.title


class ProjectAccessForm(forms.Form):
    role = forms.ChoiceField(choices=OrganizationRole.choices, widget=forms.RadioSelect)
    projects = ProjectChoiceField(queryset=Project.objects.none(), required=False, widget=forms.CheckboxSelectMultiple)

    def __init__(self, member, *args, **kwargs):
        super().__init__(*args, label_suffix='', **kwargs)
        self.fields['projects'].queryset = Project.objects.filter(organization_id=member.organization_id).order_by(
            'title', 'pk'
        )
        self.initial.update(
            role=member.role,
            projects=ProjectMember.objects.filter(
                user_id=member.user_id, project__organization_id=member.organization_id, enabled=True
            ).values_list('project_id', flat=True),
        )


@enforce_csrf_checks
@login_required
@csrf_protect
@require_http_methods(['GET', 'POST'])
def project_access(request):
    if request.user.project_access_role != OrganizationRole.ADMIN:
        raise PermissionDenied

    members = (
        OrganizationMember.objects.filter(organization_id=request.user.active_organization_id, deleted_at__isnull=True)
        .exclude(user_id=request.user.active_organization.created_by_id)
        .select_related('user')
        .order_by('user__email', 'pk')
    )
    member_id = request.POST.get('member', '') if request.method == 'POST' else request.GET.get('member', '')
    if request.method == 'GET' and not member_id:
        member_id = str(members.values_list('pk', flat=True).first() or '')
    form = None
    member = None
    if member_id:
        if not member_id.isascii() or not member_id.isdecimal():
            raise PermissionDenied
        with transaction.atomic():
            member_rows = members.select_for_update() if request.method == 'POST' else members
            member = get_object_or_404(member_rows, pk=member_id)
            form = ProjectAccessForm(member, request.POST if request.method == 'POST' else None)
            if form.is_bound and form.is_valid():
                member.role = form.cleaned_data['role']
                member.save(update_fields=['role', 'updated_at'])
                assignments = ProjectMember.objects.filter(
                    user_id=member.user_id, project__organization_id=member.organization_id
                )
                project_ids = {project.pk for project in form.cleaned_data['projects']}
                assignments.exclude(project_id__in=project_ids).update(enabled=False)
                retained = assignments.filter(project_id__in=project_ids)
                retained.update(enabled=True)
                retained_ids = set(retained.values_list('project_id', flat=True))
                ProjectMember.objects.bulk_create(
                    ProjectMember(user_id=member.user_id, project_id=project_id)
                    for project_id in project_ids - retained_ids
                )
                return redirect(f'{request.path}?member={member.pk}&saved=1')

    return render(
        request,
        'organizations/project_access.html',
        {'members': members, 'selected_member': member, 'form': form, 'saved': request.GET.get('saved') == '1'},
    )
