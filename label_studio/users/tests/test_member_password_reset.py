import time
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from django.conf import settings
from django.urls import reverse
from organizations.models import OrganizationMember
from organizations.roles import OrganizationRole
from organizations.tests.factories import OrganizationFactory
from rest_framework.test import APIClient
from users.password_reset import RESET_LINK_AGE_SECONDS
from users.step_up import SESSION_KEY
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db
NEW_PASSWORD = 'Stone fog skates at dawn 982!'


@pytest.fixture
def organization():
    return OrganizationFactory()


def add_member(organization, role, **kwargs):
    user = UserFactory(active_organization=organization, **kwargs)
    membership = OrganizationMember.objects.get(user=user, organization=organization)
    membership.role = role
    membership.save(update_fields=['role'])
    return user, membership


def sign_in(user, *, csrf=False):
    client = APIClient(enforce_csrf_checks=csrf)
    headers = {}
    if csrf:
        client.get(reverse('user-login'))
        headers['X-CSRFToken'] = client.cookies[settings.CSRF_COOKIE_NAME].value
    response = client.post(reverse('user-login'), {'email': user.email, 'password': 'testpassword'}, headers=headers)
    assert response.status_code == 302
    return client


def issue_url(organization, user):
    return f'/api/organizations/{organization.pk}/memberships/{user.pk}/password-reset/'


def redeem(client, token, password=NEW_PASSWORD, *, confirm=None, csrf_enforced=False, **kwargs):
    url = reverse('member-password-reset')
    if csrf_enforced:
        url += '?enforce_csrf_checks=1'
    return client.post(
        url,
        {'reset_token': token, 'new_password1': password, 'new_password2': password if confirm is None else confirm},
        **kwargs,
    )


def test_owner_issues_single_use_link_and_user_sets_password(organization):
    target, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    existing_session = sign_in(target)
    owner = sign_in(organization.created_by)
    response = owner.post(issue_url(organization, target))
    assert response.status_code == 201
    assert 'no-store' in response['Cache-Control']
    assert response.data['expires_in'] == 1800
    link = urlsplit(response.data['reset_path'])
    assert link.path == reverse('member-password-reset')
    assert not link.query and link.fragment

    recipient = APIClient(enforce_csrf_checks=True)
    landing = recipient.get(link.path)
    assert response.data['reset_path'].encode() not in landing.content
    csrf = recipient.cookies[settings.CSRF_COOKIE_NAME].value
    assert redeem(recipient, link.fragment, csrf_enforced=True).status_code == 403
    mismatch = redeem(recipient, link.fragment, confirm='another password', csrf_enforced=True, HTTP_X_CSRFTOKEN=csrf)
    assert 'new_password2' in mismatch.context['form'].errors
    target.refresh_from_db()
    assert target.check_password('testpassword')

    response = redeem(recipient, link.fragment, csrf_enforced=True, HTTP_X_CSRFTOKEN=csrf)
    assert response.status_code == 302
    assert response.url == reverse('member-password-reset-complete')
    target.refresh_from_db()
    assert target.check_password(NEW_PASSWORD)
    assert not target.check_password('testpassword')
    assert redeem(recipient, link.fragment, csrf_enforced=True, HTTP_X_CSRFTOKEN=csrf).status_code == 400
    assert existing_session.get('/api/current-user/whoami').status_code in (401, 403)
    assert recipient.login(email=target.email, password=NEW_PASSWORD)


def test_issuing_a_reset_link_requires_an_authorized_admin_session_and_fresh_proof(organization):
    manager, _ = add_member(organization, OrganizationRole.MANAGER)
    annotator, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    admin, _ = add_member(organization, OrganizationRole.ADMIN)
    peer, _ = add_member(organization, OrganizationRole.ADMIN)
    protected, _ = add_member(organization, OrganizationRole.ANNOTATOR, is_staff=True)
    shared, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    outside = OrganizationFactory()
    OrganizationMember.objects.create(organization=outside, user=shared)
    dropped, dropped_member = add_member(organization, OrganizationRole.ANNOTATOR)
    dropped_member.soft_delete()

    url = issue_url(organization, annotator) + '?enforce_csrf_checks=1'
    assert APIClient().post(url).status_code == 403
    assert sign_in(manager).post(url).status_code == 403
    admin_client = sign_in(admin, csrf=True)
    admin_client.get(reverse('member-password-reset'))
    csrf = admin_client.cookies[settings.CSRF_COOKIE_NAME].value
    assert admin_client.post(url).status_code == 403
    session = admin_client.session
    session[SESSION_KEY] = 0
    session.save()
    admin_client.cookies[settings.SESSION_COOKIE_NAME] = session.session_key
    challenge = admin_client.post(url, HTTP_X_CSRFTOKEN=csrf)
    assert challenge.status_code == 403
    assert challenge.data['display_context']['step_up']['method'] == 'password'
    assert (
        admin_client.post(
            '/api/current-user/step-up', {'current_password': 'testpassword'}, format='json', HTTP_X_CSRFTOKEN=csrf
        ).status_code
        == 204
    )
    assert admin_client.post(url, HTTP_X_CSRFTOKEN=csrf).status_code == 201
    assert admin_client.post(issue_url(outside, outside.created_by), HTTP_X_CSRFTOKEN=csrf).status_code == 403
    for target in (admin, peer, organization.created_by, protected, shared, dropped):
        assert admin_client.post(issue_url(organization, target), HTTP_X_CSRFTOKEN=csrf).status_code == 404

    roster = admin_client.get(f'/api/organizations/{organization.pk}/memberships').data['results']
    assert {member['user']['id'] for member in roster if member['can_reset_password']} == {manager.pk, annotator.pk}
    owner = sign_in(organization.created_by)
    assert owner.post(issue_url(organization, peer)).status_code == 201


def test_expired_modified_and_revoked_links_cannot_change_password(organization):
    admin, membership = add_member(organization, OrganizationRole.ADMIN)
    target, _ = add_member(organization, OrganizationRole.ANNOTATOR)
    link = sign_in(admin).post(issue_url(organization, target)).data['reset_path']
    token = urlsplit(link).fragment
    recipient = APIClient()
    with patch('django.core.signing.time.time', return_value=time.time() + RESET_LINK_AGE_SECONDS + 1):
        assert redeem(recipient, token).status_code == 400
    assert redeem(recipient, f'{token}x').status_code == 400
    membership.role = OrganizationRole.MANAGER
    membership.save(update_fields=['role'])
    assert redeem(recipient, token).status_code == 400
    target.refresh_from_db()
    assert target.check_password('testpassword')
