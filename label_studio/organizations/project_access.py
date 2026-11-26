from core.api_permissions import OrganizationAdminOnly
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
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView


def replace_assignments(assignments, field, selected_ids, **defaults):
    selection = {f'{field}__in': selected_ids}
    assignments.exclude(**selection).update(enabled=False)
    retained = assignments.filter(**selection)
    retained.update(enabled=True)
    retained_ids = set(retained.values_list(field, flat=True))
    ProjectMember.objects.bulk_create(
        ProjectMember(**defaults, **{field: selected_id}) for selected_id in selected_ids - retained_ids
    )


class ProjectPickerWidget(forms.CheckboxSelectMultiple):
    def value_from_datadict(self, data, files, name):
        selection = data.get(f'{name}_selection')
        if selection is None:
            return super().value_from_datadict(data, files, name)
        return selection.split(',') if selection else []


class ProjectChoiceField(forms.ModelMultipleChoiceField):
    def label_from_instance(self, project):
        return project.title


class ProjectAccessForm(forms.Form):
    role = forms.ChoiceField(choices=OrganizationRole.choices, widget=forms.RadioSelect)
    projects = ProjectChoiceField(queryset=Project.objects.none(), required=False, widget=ProjectPickerWidget)

    def __init__(self, member, *args, **kwargs):
        super().__init__(*args, label_suffix='', **kwargs)
        self.fields['projects'].queryset = (
            Project.objects.filter(organization_id=member.organization_id).only('id', 'title').order_by('title', 'pk')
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
            member_rows = members.select_for_update(of=('self',)) if request.method == 'POST' else members
            member = get_object_or_404(member_rows, pk=member_id)
            form = ProjectAccessForm(member, request.POST if request.method == 'POST' else None)
            if form.is_bound and form.is_valid():
                member.role = form.cleaned_data['role']
                member.save(update_fields=['role', 'updated_at'])
                assignments = ProjectMember.objects.filter(
                    user_id=member.user_id, project__organization_id=member.organization_id
                )
                project_ids = {project.pk for project in form.cleaned_data['projects']}
                replace_assignments(assignments, 'project_id', project_ids, user_id=member.user_id)
                return redirect(f'{request.path}?member={member.pk}&saved=1')

    return render(
        request,
        'organizations/project_access.html',
        {'members': members, 'selected_member': member, 'form': form, 'saved': request.GET.get('saved') == '1'},
    )


class ProjectAccessMembersSerializer(serializers.Serializer):
    user_ids = serializers.ListField(child=serializers.IntegerField(min_value=1))


class ProjectAccessMembersAPI(APIView):
    permission_classes = [OrganizationAdminOnly]

    def get_project(self, request, pk):
        return get_object_or_404(Project.objects.for_user(request.user).only('pk', 'organization_id'), pk=pk)

    def get_members(self, request, project):
        return OrganizationMember.objects.filter(
            organization_id=project.organization_id,
            deleted_at__isnull=True,
            role__in=(OrganizationRole.MANAGER, OrganizationRole.ANNOTATOR),
        ).exclude(user_id=request.user.active_organization.created_by_id)

    def get(self, request, pk):
        project = self.get_project(request, pk)
        members = self.get_members(request, project).select_related('user').order_by('user__email', 'pk')
        assigned = set(project.members.filter(enabled=True).values_list('user_id', flat=True))
        return Response(
            {
                'members': [
                    {
                        'id': member.user_id,
                        'name': member.user.get_full_name(),
                        'email': member.user.email,
                        'role_label': member.get_role_display(),
                        'assigned': member.user_id in assigned,
                    }
                    for member in members
                ]
            }
        )

    @transaction.atomic
    def put(self, request, pk):
        project = self.get_project(request, pk)
        serializer = ProjectAccessMembersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        selected_ids = set(serializer.validated_data['user_ids'])
        eligible_ids = set(
            self.get_members(request, project).order_by('pk').select_for_update().values_list('user_id', flat=True)
        )
        if not selected_ids <= eligible_ids:
            raise ValidationError({'user_ids': 'Select project managers and annotators in your organization.'})

        assignments = project.members.filter(user_id__in=eligible_ids)
        replace_assignments(assignments, 'user_id', selected_ids, project_id=project.pk)
        return Response(status=204)
