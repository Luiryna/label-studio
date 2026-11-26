from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import reverse
from django.utils import timezone
from labels_manager.models import Label, LabelLink
from organizations.models import OrganizationMember
from organizations.roles import OrganizationRole
from organizations.tests.factories import OrganizationFactory
from projects.models import ProjectMember
from projects.tests.factories import ProjectFactory
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient
from tasks.tests.factories import AnnotationFactory, TaskFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

LABEL_CONFIG = (
    '<View><Text name="text" value="$text"/>'
    '<Choices name="choice" toName="text"><Choice value="yes"/></Choices></View>'
)


@pytest.fixture
def organization():
    organization = OrganizationFactory()
    organization.jwt.legacy_api_tokens_enabled = True
    organization.jwt.save(update_fields=['legacy_api_tokens_enabled'])
    return organization


@pytest.fixture
def projects(organization):
    return (
        ProjectFactory(organization=organization, title='Assigned', label_config=LABEL_CONFIG),
        ProjectFactory(organization=organization, title='Unassigned', label_config=LABEL_CONFIG),
    )


def add_member(organization, role):
    user = UserFactory(active_organization=organization)
    member = OrganizationMember.objects.get(user=user, organization=organization)
    member.role = role
    member.save(update_fields=['role'])
    return user, member


def login(client, user):
    client.logout()
    response = client.post('/user/login/', {'email': user.email, 'password': 'testpassword'})
    assert response.status_code == 302


def test_manager_only_lists_and_edits_assigned_projects(organization, projects):
    assigned, unassigned = projects
    manager, _ = add_member(organization, OrganizationRole.MANAGER)
    ProjectMember.objects.create(user=manager, project=assigned)
    ProjectMember.objects.create(user=manager, project=unassigned, enabled=False)
    task = TaskFactory(project=assigned)
    hidden_task = TaskFactory(project=unassigned)
    annotation = AnnotationFactory(task=task, completed_by=organization.created_by, result=[])

    client = APIClient()
    token, _ = Token.objects.get_or_create(user=manager)
    client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')

    response = client.get('/api/projects/')
    assert response.status_code == 200
    assert [project['id'] for project in response.data['results']] == [assigned.pk]
    assert client.get('/api/projects/counts/').data['count'] == 1
    assert client.get('/api/projects/', {'search': 'Unassigned'}).data['count'] == 0
    assert client.patch(f'/api/projects/{assigned.pk}/', {'title': 'Edited'}, format='json').status_code == 200
    assert client.patch(f'/api/annotations/{annotation.pk}/', {'lead_time': 4}, format='json').status_code == 200
    task_response = client.get(f'/api/tasks/{task.pk}/', {'annotations_stub': 'true'})
    assert task_response.status_code == 200
    author = task_response.data['annotations'][0]['completed_by']
    assert author['id'] == organization.created_by_id
    assert author['email'] == organization.created_by.email
    assert 'phone' not in author
    assert client.get(f'/api/users/{organization.created_by_id}/').status_code == 403
    assert client.get(f'/api/projects/{unassigned.pk}/').status_code == 404
    assert client.get(f'/api/tasks/{hidden_task.pk}/').status_code == 404
    assert client.get(f'/api/projects/{assigned.pk}/export/formats').status_code == 200
    assert client.get(f'/api/projects/{unassigned.pk}/export/formats').status_code == 404
    assert client.get(f'/api/projects/{assigned.pk}/export?exportType=JSON').status_code == 200
    assert client.post(f'/api/projects/{assigned.pk}/import', [{'text': 'New item'}], format='json').status_code == 201
    assert client.post('/api/projects/', {'title': 'New'}, format='json').status_code == 403
    assert client.delete(f'/api/projects/{assigned.pk}/').status_code == 403
    assert client.get('/api/webhooks/').status_code == 403


def test_annotator_only_writes_own_annotations(organization, projects):
    assigned, unassigned = projects
    annotator, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    ProjectMember.objects.create(user=annotator, project=assigned)
    task = TaskFactory(project=assigned)
    own = AnnotationFactory(task=task, completed_by=annotator, result=[])
    others = AnnotationFactory(task=task, completed_by=organization.created_by, result=[])

    client = APIClient()
    login(client, annotator)

    url = f'/api/tasks/{task.pk}/annotations/'
    response = client.get(url)
    assert response.status_code == 200
    assert [annotation['id'] for annotation in response.data] == [own.pk]
    assert client.patch(f'/api/annotations/{own.pk}/', {'lead_time': 4}, format='json').status_code == 200
    assert client.patch(f'/api/annotations/{others.pk}/', {'lead_time': 4}, format='json').status_code == 403
    assert client.delete(f'/api/tasks/{task.pk}/').status_code == 403
    assert client.delete(f'/api/projects/{assigned.pk}/model-versions/', {'model_version': 'any'}).status_code == 403
    assert client.get(f'/api/projects/{assigned.pk}/export').status_code == 403
    assert client.post(f'/api/projects/{assigned.pk}/import', [], format='json').status_code == 403
    assert client.get(f'/projects/{assigned.pk}/settings/').status_code == 403
    assert client.get(f'/projects/{unassigned.pk}/data/').status_code == 404


@pytest.mark.parametrize('role', [OrganizationRole.ANNOTATOR, OrganizationRole.MANAGER])
def test_project_member_reads_labels_for_assigned_projects_only(organization, projects, role):
    assigned, unassigned = projects
    user, _ = add_member(organization, role)
    ProjectMember.objects.create(user=user, project=assigned)
    label = Label.objects.create(
        organization=organization, created_by=organization.created_by, title='Example', value='Example'
    )
    visible = LabelLink.objects.create(project=assigned, label=label, from_name='choice')
    hidden = LabelLink.objects.create(project=unassigned, label=label, from_name='choice')

    client = APIClient()
    login(client, user)
    response = client.get('/api/label_links/', {'project': assigned.pk, 'expand': 'label'})
    assert response.status_code == 200
    assert [link['id'] for link in response.data['results']] == [visible.pk]
    assert response.data['results'][0]['label']['title'] == 'Example'
    assert 'links' not in response.data['results'][0]['label']
    assert 'projects' not in response.data['results'][0]['label']
    assert client.get('/api/label_links/').data['count'] == 1
    assert client.get('/api/label_links/', {'project': unassigned.pk}).data['count'] == 0
    assert client.get(f'/api/label_links/{hidden.pk}/').status_code == 404
    assert client.delete(f'/api/label_links/{visible.pk}/').status_code == 403
    assert client.get('/api/labels/').status_code == 403


def test_admin_assigns_and_revokes_project_access(organization, projects):
    assigned, unassigned = projects
    user, member = add_member(organization, OrganizationRole.ANNOTATOR)
    client = APIClient()
    url = reverse('organizations:project-access')
    memberships_url = f'/api/organizations/{organization.pk}/memberships'

    login(client, user)
    assert client.get(url).status_code == 403
    assert client.get(memberships_url).status_code == 403
    assert client.post(url, {'member': member.pk, 'role': 'admin', 'projects': [assigned.pk]}).status_code == 403

    login(client, organization.created_by)
    page = client.get(url)
    assert page.status_code == 200
    assert page.context['selected_member'].pk == member.pk
    assert b'Project access' in page.content
    assert b'(id=' not in page.content
    response = client.post(url, {'member': member.pk, 'role': 'manager', 'projects': [assigned.pk]})
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.role == OrganizationRole.MANAGER
    members_response = client.get(memberships_url)
    assert members_response.status_code == 200
    roles = {row['user']['id']: row['role_label'] for row in members_response.data['results']}
    assert roles == {organization.created_by_id: 'Administrator', user.pk: 'Project Manager'}

    login(client, user)
    assert client.get(memberships_url).status_code == 403
    assert client.get(f'/api/projects/{assigned.pk}/').status_code == 200
    assert client.get(f'/api/projects/{unassigned.pk}/').status_code == 404

    login(client, organization.created_by)
    assert client.post(url, {'member': member.pk, 'role': 'manager'}).status_code == 302
    login(client, user)
    assert client.get(f'/api/projects/{assigned.pk}/').status_code == 404


def test_organization_project_picker_submits_one_field_across_pages(organization, projects):
    user, member = add_member(organization, OrganizationRole.MANAGER)
    other_project = ProjectFactory()
    client = APIClient()
    login(client, organization.created_by)
    url = reverse('organizations:project-access')
    role = {'member': member.pk, 'role': 'manager'}

    response = client.post(url, {**role, 'projects_selection': ','.join(str(project.pk) for project in projects)})
    assert response.status_code == 302
    assigned = ProjectMember.objects.filter(user=user, enabled=True)
    assert set(assigned.values_list('project_id', flat=True)) == {project.pk for project in projects}

    response = client.post(url, {**role, 'projects_selection': f'{projects[0].pk},{other_project.pk}'})
    assert response.status_code == 200
    assert 'projects' in response.context['form'].errors
    assert assigned.count() == 2

    assert client.post(url, {**role, 'projects_selection': ''}).status_code == 302
    assert not assigned.exists()


def test_member_picker_search_paginates_and_preserves_current_member(organization, projects):
    user, member = add_member(organization, OrganizationRole.MANAGER)
    user.email = 'selected@example.test'
    user.save(update_fields=['email'])
    matches = []
    for index in range(11):
        match, membership = add_member(organization, OrganizationRole.ANNOTATOR)
        match.email = f'annotator-{index:02}@example.test'
        match.first_name = 'Анна'
        match.last_name = 'Коваль'
        match.save(update_fields=['email', 'first_name', 'last_name'])
        matches.append(membership.pk)
    removed, removed_member = add_member(organization, OrganizationRole.ANNOTATOR)
    removed.email = 'annotator-deleted@example.test'
    removed.save(update_fields=['email'])
    removed_member.soft_delete()
    outsider, _ = add_member(OrganizationFactory(), OrganizationRole.MANAGER)
    outsider.email = 'annotator-outside@example.test'
    outsider.save(update_fields=['email'])

    client = APIClient()
    url = reverse('organizations:project-access')
    headers = {'X-Project-Access-Members': '1'}
    login(client, user)
    assert client.get(url, headers=headers).status_code == 403
    login(client, organization.created_by)

    page = client.get(url, {'member_q': 'КОВАЛЬ анна', 'member': member.pk})
    assert [item.pk for item in page.context['member_page']] == matches[:10]
    assert page.context['member_page'].paginator.count == 11
    assert page.context['selected_member'].pk == member.pk
    assert b'Save access' in page.content

    query = {'member_q': 'ANNOTATOR', 'member_page': 2, 'member': member.pk}
    page_two = client.get(url, query, headers=headers)
    assert [item.pk for item in page_two.context['member_page']] == matches[10:]
    assert page_two.context['member_page'].paginator.count == 11
    assert b'Save access' not in page_two.content
    assert 'X-Project-Access-Members' in page_two['Vary']
    assert b'No members match your search.' in client.get(url, {'member_q': '[.*]'}, headers=headers).content

    response = client.post(f'{url}?member_q=ANNOTATOR&member_page=2', {'member': member.pk, 'role': 'manager'})
    assert response.status_code == 302
    assert parse_qs(urlsplit(response.url).query) == {
        'member_q': ['ANNOTATOR'],
        'member_page': ['2'],
        'member': [str(member.pk)],
        'saved': ['1'],
    }


def test_admin_manages_members_of_one_project(organization, projects):
    project, other_project = projects
    manager, _ = add_member(organization, OrganizationRole.MANAGER)
    annotator, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    admin, _ = add_member(organization, OrganizationRole.ADMIN)
    deleted, deleted_member = add_member(organization, OrganizationRole.ANNOTATOR)
    deleted_member.deleted_at = timezone.now()
    deleted_member.save(update_fields=['deleted_at'])
    outsider, _ = add_member(OrganizationFactory(), OrganizationRole.MANAGER)
    outsider_project = ProjectFactory(organization=outsider.active_organization)
    ProjectMember.objects.create(user=manager, project=project)
    ProjectMember.objects.create(user=annotator, project=project, enabled=False)
    ProjectMember.objects.create(user=manager, project=other_project)

    client = APIClient()
    url = reverse('projects:api:project-access-members', kwargs={'pk': project.pk})
    for user in (manager, annotator):
        login(client, user)
        assert client.get(url).status_code == 403
        assert client.put(url, {'user_ids': []}, format='json').status_code == 403

    login(client, organization.created_by)
    assert (
        client.get(reverse('projects:api:project-access-members', kwargs={'pk': outsider_project.pk})).status_code
        == 404
    )
    assert {row['id']: (row['role_label'], row['assigned']) for row in client.get(url).data['members']} == {
        manager.pk: ('Project Manager', True),
        annotator.pk: ('Annotator', False),
    }
    for user in (admin, deleted, outsider):
        assert client.put(url, {'user_ids': [user.pk]}, format='json').status_code == 400
    assert ProjectMember.objects.get(user=manager, project=project).enabled

    assert client.put(url, {'user_ids': [annotator.pk]}, format='json').status_code == 204
    assert not ProjectMember.objects.get(user=manager, project=project).enabled
    assert ProjectMember.objects.get(user=manager, project=other_project).enabled
    assert ProjectMember.objects.get(user=annotator, project=project).enabled
    assert client.put(url, {'user_ids': []}, format='json').status_code == 204
    assert not project.members.filter(enabled=True).exists()


def test_owner_removes_member_without_losing_annotations(organization, projects):
    project, _ = projects
    user, member = add_member(organization, OrganizationRole.ANNOTATOR)
    delegated_admin, _ = add_member(organization, OrganizationRole.ADMIN)
    assignment = ProjectMember.objects.create(user=user, project=project)
    other_organization = OrganizationFactory()
    OrganizationMember.objects.create(user=user, organization=other_organization)
    other_project = ProjectFactory(organization=other_organization)
    other_assignment = ProjectMember.objects.create(user=user, project=other_project)

    task = TaskFactory(project=project)
    result = [{'from_name': 'choice', 'to_name': 'text', 'type': 'choices', 'value': {'choices': ['yes']}}]
    annotation = AnnotationFactory(task=task, project=project, completed_by=user, result=result)
    member_url = f'/api/organizations/{organization.pk}/memberships/{user.pk}/'
    annotation_url = f'/api/annotations/{annotation.pk}/'
    affected_client = APIClient()
    login(affected_client, user)
    assert affected_client.get(annotation_url).status_code == 200

    client = APIClient()
    login(client, delegated_admin)
    assert client.delete(member_url).status_code == 403

    login(client, organization.created_by)
    assert (
        client.delete(f'/api/organizations/{organization.pk}/memberships/{organization.created_by_id}/').status_code
        == 405
    )
    assert client.delete(member_url).status_code == 204
    assert client.delete(member_url).status_code == 404
    member.refresh_from_db()
    user.refresh_from_db()
    assignment.refresh_from_db()
    other_assignment.refresh_from_db()
    assert member.deleted_at is not None
    assert user.active_organization_id == other_organization.pk
    assert not assignment.enabled
    assert other_assignment.enabled
    assert affected_client.get(f'/api/projects/{project.pk}/').status_code == 404
    assert affected_client.get(f'/api/projects/{other_project.pk}/').status_code == 200

    roster = client.get(f'/api/organizations/{organization.pk}/memberships', {'exclude_removed': 'true'}).data
    assert {row['user']['id'] for row in roster['results']} == {delegated_admin.pk, organization.created_by_id}
    response = client.get(annotation_url)
    assert response.status_code == 200
    assert response.data['result'] == result
    assert f'Deleted User {user.pk}' in response.data['created_username']
    annotation.refresh_from_db()
    assert annotation.completed_by_id == user.pk
