import { format } from "date-fns";
import { useRef, useState } from "react";
import { NavLink } from "react-router-dom";
import { IconCross } from "@humansignal/icons";
import { Avatar, Button, ModalWindow, useToast } from "@humansignal/ui";
import { API } from "../../../providers/ApiProvider";
import { cn } from "../../../utils/bem";
import { PasswordResetAction } from "./PasswordResetAction";
import "./SelectedUser.prefix.css";

const UserProjectsLinks = ({ projects }) => {
  return (
    <div className={cn("user-info").elem("links-list").toClassName()}>
      {projects.map((project) => (
        <NavLink
          className={cn("user-info").elem("project-link").toClassName()}
          key={`project-${project.id}`}
          to={`/projects/${project.id}`}
          data-external
        >
          {project.title}
        </NavLink>
      ))}
    </div>
  );
};

export const SelectedUser = ({ user, organizationId, canRemove, onClose, onRemoved }) => {
  const fullName = [user.first_name, user.last_name]
    .filter((n) => !!n)
    .join(" ")
    .trim();

  return (
    <div className={cn("user-info").toClassName()}>
      <Button
        look="ghost"
        onClick={onClose}
        className="absolute top-[20px] right-[24px]"
        aria-label="Close user details"
      >
        <IconCross />
      </Button>

      <div className={cn("user-info").elem("header").toClassName()}>
        <Avatar user={user} size="larger" />
        <div className={cn("user-info").elem("info-wrapper").toClassName()}>
          {fullName && <div className={cn("user-info").elem("full-name").toClassName()}>{fullName}</div>}
          <p className={cn("user-info").elem("email").toClassName()}>{user.email}</p>
        </div>
      </div>

      {user.phone && (
        <div className={cn("user-info").elem("section").toClassName()}>
          <a href={`tel:${user.phone}`}>{user.phone}</a>
        </div>
      )}

      {!!user.created_projects.length && (
        <div className={cn("user-info").elem("section").toClassName()}>
          <div className={cn("user-info").elem("section-title").toClassName()}>Created Projects</div>

          <UserProjectsLinks projects={user.created_projects} />
        </div>
      )}

      {!!user.contributed_to_projects.length && (
        <div className={cn("user-info").elem("section").toClassName()}>
          <div className={cn("user-info").elem("section-title").toClassName()}>Contributed to</div>

          <UserProjectsLinks projects={user.contributed_to_projects} />
        </div>
      )}

      <p className={cn("user-info").elem("last-active").toClassName()}>
        Last activity on: {format(new Date(user.last_activity), "dd MMM yyyy, KK:mm a")}
      </p>
      {(user.canResetPassword || canRemove) && (
        <div className="mt-wide flex flex-wrap gap-tight border-t border-neutral-border pt-base">
          {user.canResetPassword && <PasswordResetAction user={user} organizationId={organizationId} />}
          {canRemove && <RemoveMember user={user} organizationId={organizationId} onRemoved={onRemoved} />}
        </div>
      )}
    </div>
  );
};

const RemoveMember = ({ user, organizationId, onRemoved }) => {
  const toast = useToast();
  const trigger = useRef(null);
  const [open, setOpen] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [failed, setFailed] = useState(false);

  async function remove() {
    setRemoving(true);
    setFailed(false);
    const result = await API.invoke("removeOrganizationMember", { pk: organizationId, userPk: user.id });
    if (result?.$meta?.status === 204) {
      toast.show({ message: "Member removed from the organization" });
      onRemoved();
      return;
    }
    setFailed(true);
    setRemoving(false);
  }

  return (
    <>
      <Button
        ref={trigger}
        look="outlined"
        variant="negative"
        onClick={() => {
          setFailed(false);
          setOpen(true);
        }}
      >
        Remove from organization
      </Button>
      <ModalWindow
        open={open}
        onOpenChange={(next) => !removing && setOpen(next)}
        onCloseAutoFocus={(event) => {
          event.preventDefault();
          trigger.current?.focus();
        }}
        title="Remove from organization?"
        size="small"
        trapFocus
        closeOnScrimClick={false}
        footer={
          <div className="flex gap-tight">
            <Button look="outlined" variant="neutral" disabled={removing} onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button variant="negative" disabled={removing} onClick={remove}>
              {removing ? "Removing…" : "Remove member"}
            </Button>
          </div>
        }
      >
        <p>
          <strong className="break-all">{user.email}</strong> will lose access to this organization and its projects.
          Their annotations will stay in the projects and appear under a deleted user label.
        </p>
        {failed && (
          <p className="mt-base text-negative-content" role="alert">
            Couldn’t remove this member. Try again or refresh the member list.
          </p>
        )}
      </ModalWindow>
    </>
  );
};
