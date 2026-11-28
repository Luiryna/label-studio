from core.api_permissions import OrganizationAdminOnly
from core.middleware import enforce_csrf_checks
from django.contrib.auth.forms import SetPasswordForm
from django.contrib.auth.hashers import UNUSABLE_PASSWORD_PREFIX
from django.contrib.auth.password_validation import password_changed
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods
from organizations.models import OrganizationMember
from organizations.roles import OrganizationRole
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView
from users.models import User
from users.step_up import is_cookie_session, require_step_up

RESET_LINK_AGE_SECONDS = 30 * 60
RESET_LINK_SALT = 'label-studio.organization-password-reset'


def eligible_password_reset_members(issuer_id, organization_id):
    issuer = OrganizationMember.objects.filter(
        user_id=issuer_id, organization_id=organization_id, deleted_at__isnull=True, user__is_active=True
    ).filter(Q(role=OrganizationRole.ADMIN) | Q(organization__created_by_id=issuer_id))
    other_memberships = OrganizationMember.objects.filter(
        user_id=OuterRef('user_id'), deleted_at__isnull=True
    ).exclude(organization_id=organization_id)
    return (
        OrganizationMember.objects.filter(
            Exists(issuer),
            ~Exists(other_memberships),
            organization_id=organization_id,
            deleted_at__isnull=True,
            user__is_active=True,
            user__is_staff=False,
            user__is_superuser=False,
            user__organization__isnull=True,
        )
        .filter(
            Q(role__in=(OrganizationRole.MANAGER, OrganizationRole.ANNOTATOR))
            | Q(organization__created_by_id=issuer_id)
        )
        .exclude(Q(user_id=issuer_id) | Q(user__password__startswith=UNUSABLE_PASSWORD_PREFIX))
    )


@method_decorator(enforce_csrf_checks, name='dispatch')
@method_decorator(never_cache, name='dispatch')
class MemberPasswordResetLinkAPI(APIView):
    authentication_classes = [SessionAuthentication]
    permission_classes = [OrganizationAdminOnly]

    def post(self, request, pk, user_pk):
        if pk != request.user.active_organization_id or not is_cookie_session(request):
            raise PermissionDenied
        members = eligible_password_reset_members(request.user.pk, pk).select_related('user')
        member = get_object_or_404(members, user_id=user_pk)
        require_step_up(request)
        token = signing.dumps(
            [request.user.pk, pk, member.pk, default_token_generator.make_token(member.user)], salt=RESET_LINK_SALT
        )
        return Response(
            {'reset_path': f'{reverse("member-password-reset")}#{token}', 'expires_in': RESET_LINK_AGE_SECONDS},
            status=201,
        )


@enforce_csrf_checks
@csrf_protect
@never_cache
@sensitive_post_parameters()
@require_http_methods(['GET', 'POST'])
def member_password_reset(request):
    context = {}
    status = 200
    if request.method == 'GET':
        context['form'] = SetPasswordForm(None)
    else:
        token = request.POST.get('reset_token', '')
        try:
            if not token or len(token) > 512:
                raise signing.BadSignature
            issuer_id, organization_id, member_id, password_token = signing.loads(
                token, salt=RESET_LINK_SALT, max_age=RESET_LINK_AGE_SECONDS
            )
        except signing.BadSignature:
            member = None
        else:
            members = eligible_password_reset_members(issuer_id, organization_id).filter(pk=member_id)
            member = members.select_related('user').first()

        if member and default_token_generator.check_token(member.user, password_token):
            form = SetPasswordForm(member.user, request.POST)
            if not form.is_valid():
                context.update(form=form, reset_token=token)
            else:
                old_hash = member.user.password
                user = form.save(commit=False)
                # Recheck eligibility and the old hash in the write so simultaneous submissions can only succeed once.
                with transaction.atomic():
                    updated = User.objects.filter(
                        pk=user.pk,
                        password=old_hash,
                        email=user.email,
                        last_login=user.last_login,
                        pk__in=members.values('user_id'),
                    ).update(password=user.password)
                    if updated:
                        password_changed(form.cleaned_data['new_password1'], user)
                        return redirect('member-password-reset-complete')

        if 'form' not in context:
            context['invalid_link'] = True
            status = 400
    return render(request, 'users/member_password_reset.html', context, status=status)


@never_cache
def member_password_reset_complete(request):
    return render(request, 'users/member_password_reset.html', {'complete': True})
