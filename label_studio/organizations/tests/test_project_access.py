import pytest
from django.urls import reverse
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


def test_admin_assigns_and_revokes_project_access(organization, projects):
    assigned, unassigned = projects
    user, member = add_member(organization, OrganizationRole.ANNOTATOR)
    client = APIClient()
    url = reverse('organizations:project-access')

    login(client, user)
    assert client.get(url).status_code == 403
    assert client.post(url, {'member': member.pk, 'role': 'admin', 'projects': [assigned.pk]}).status_code == 403

    login(client, organization.created_by)
    assert client.get(url, {'member': member.pk}).status_code == 200
    response = client.post(url, {'member': member.pk, 'role': 'manager', 'projects': [assigned.pk]})
    assert response.status_code == 302
    member.refresh_from_db()
    assert member.role == OrganizationRole.MANAGER

    login(client, user)
    assert client.get(f'/api/projects/{assigned.pk}/').status_code == 200
    assert client.get(f'/api/projects/{unassigned.pk}/').status_code == 404

    login(client, organization.created_by)
    assert client.post(url, {'member': member.pk, 'role': 'manager'}).status_code == 302
    login(client, user)
    assert client.get(f'/api/projects/{assigned.pk}/').status_code == 404
