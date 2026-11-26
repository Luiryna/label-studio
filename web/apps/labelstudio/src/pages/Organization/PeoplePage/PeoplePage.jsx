import { Button, buttonVariant, ModalWindow } from "@humansignal/ui";
import { useCallback, useMemo, useState } from "react";
import { useUpdatePageTitle } from "@humansignal/core";
import { HeidiTips } from "../../../components/HeidiTips/HeidiTips";
import { Space } from "../../../components/Space/Space";
import { cn } from "../../../utils/bem";
import { FF_AUTH_TOKENS, FF_LSDV_E_297, isFF } from "../../../utils/feature-flags";
import { absoluteURL } from "../../../utils/helpers";
import "./PeopleInvitation.prefix.css";
import { PeopleList } from "./PeopleList";
import "./PeoplePage.prefix.css";
import { TokenSettingsModal } from "@humansignal/app-common/blocks/TokenSettingsModal";
import { IconPlus } from "@humansignal/icons";
import { useToast } from "@humansignal/ui";
import { InviteLink } from "./InviteLink";
import { SelectedUser } from "./SelectedUser";

export const PeoplePage = () => {
  const [tokenSettingsOpen, setTokenSettingsOpen] = useState(false);
  const toast = useToast();
  const [selectedUser, setSelectedUser] = useState(null);
  const [invitationOpen, setInvitationOpen] = useState(false);
  const [peopleVersion, setPeopleVersion] = useState(0);
  const currentUser = window.APP_SETTINGS?.user;

  useUpdatePageTitle("People");

  const selectUser = useCallback(
    (user) => {
      setSelectedUser(user);

      if (user) localStorage.setItem("selectedUser", user.id);
      else localStorage.removeItem("selectedUser");
    },
    [setSelectedUser],
  );

  const showApiTokenSettingsModal = useCallback(() => {
    setTokenSettingsOpen(true);
    __lsa("organization.token_settings");
  }, []);

  const defaultSelected = useMemo(() => {
    return localStorage.getItem("selectedUser");
  }, []);

  return (
    <div className={cn("people").toClassName()}>
      <div className={cn("people").elem("controls").toClassName()}>
        <Space spread>
          <Space />

          <Space>
            <a
              className={buttonVariant({ look: "outlined" })}
              href={absoluteURL("/people/project-access/")}
              data-external
            >
              <span className="px-tight">Project access</span>
            </a>
            {isFF(FF_AUTH_TOKENS) && (
              <Button look="outlined" onClick={showApiTokenSettingsModal} aria-label="Show API token settings">
                API Tokens Settings
              </Button>
            )}
            <Button
              leading={<IconPlus className="!h-4" />}
              onClick={() => setInvitationOpen(true)}
              aria-label="Invite new member"
            >
              Add Members
            </Button>
          </Space>
        </Space>
      </div>
      <div className={cn("people").elem("content").toClassName()}>
        <PeopleList
          organizationId={currentUser?.activeOrganizationId}
          refreshVersion={peopleVersion}
          selectedUser={selectedUser}
          defaultSelected={defaultSelected}
          onSelect={selectUser}
        />

        {selectedUser ? (
          <SelectedUser
            key={selectedUser.id}
            user={selectedUser}
            organizationId={currentUser?.activeOrganizationId}
            canRemove={currentUser?.canRemoveOrganizationMembers && currentUser.id !== selectedUser.id}
            onClose={() => selectUser(null)}
            onRemoved={() => {
              selectUser(null);
              setPeopleVersion((version) => version + 1);
            }}
          />
        ) : (
          isFF(FF_LSDV_E_297) && <HeidiTips collection="organizationPage" />
        )}
      </div>
      <InviteLink
        opened={invitationOpen}
        onClosed={() => {
          console.log("hidden");
          setInvitationOpen(false);
        }}
      />
      <ModalWindow
        open={tokenSettingsOpen}
        onOpenChange={setTokenSettingsOpen}
        title="API Token Settings"
        size="small"
        dataTestId="api-token-settings-modal"
      >
        {tokenSettingsOpen && (
          <TokenSettingsModal
            onSaved={() => {
              toast.show({ message: "API Token settings saved" });
              setTokenSettingsOpen(false);
            }}
          />
        )}
      </ModalWindow>
    </div>
  );
};

PeoplePage.title = "People";
PeoplePage.path = "/";
