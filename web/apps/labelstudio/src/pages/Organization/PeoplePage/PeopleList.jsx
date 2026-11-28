import { formatDistance } from "date-fns";
import { useCallback, useEffect, useRef, useState } from "react";
import { Avatar, Button } from "@humansignal/ui";
import { Pagination, Spinner } from "../../../components";
import { usePage, usePageSize } from "../../../components/Pagination/Pagination";
import { API } from "../../../providers/ApiProvider";
import { cn } from "../../../utils/bem";
import { isDefined } from "../../../utils/helpers";
import "./PeopleList.prefix.css";
import { CopyableTooltip } from "../../../components/CopyableTooltip/CopyableTooltip";

export const PeopleList = ({ organizationId, onSelect, selectedUser, defaultSelected, refreshVersion }) => {
  const [usersList, setUsersList] = useState();
  const [currentPage, setCurrentPage] = usePage("page", 1);
  const [currentPageSize, setCurrentPageSize] = usePageSize("page_size", 30);
  const [totalItems, setTotalItems] = useState(0);
  const [loadFailed, setLoadFailed] = useState(false);
  const pagination = useRef({ page: currentPage, pageSize: currentPageSize });
  const latestRequest = useRef(0);
  const restoredSelection = useRef(false);
  const hasRoleColumn = usersList?.some(({ role_label }) => role_label);

  const fetchUsers = useCallback(
    async (page, pageSize) => {
      pagination.current = { page, pageSize };
      const request = ++latestRequest.current;
      const getPage = (number) =>
        API.invoke("memberships", {
          pk: organizationId,
          contributed_to_projects: 1,
          exclude_removed: 1,
          page: number,
          page_size: pageSize,
        });
      let response = await getPage(page);
      const needsFirstPage = page > 1 && response?.$meta?.status === 404;
      if (needsFirstPage) response = await getPage(1);
      if (request !== latestRequest.current) return;

      setLoadFailed(!response?.results);
      if (!response?.results) return;
      if (needsFirstPage) {
        page = 1;
        const url = new URL(location.href);
        url.searchParams.set("page", "1");
        history.replaceState(history.state, "", url);
      }
      pagination.current = { page, pageSize };
      setCurrentPage(page);
      setCurrentPageSize(pageSize);
      setUsersList(response.results);
      setTotalItems(response.count);
    },
    [organizationId, setCurrentPage, setCurrentPageSize],
  );

  const selectUser = useCallback(
    (user, canResetPassword) => {
      if (selectedUser?.id === user.id) {
        onSelect?.(null);
      } else {
        onSelect?.({ ...user, canResetPassword });
      }
    },
    [onSelect, selectedUser],
  );

  useEffect(() => {
    const { page, pageSize } = pagination.current;
    fetchUsers(page, pageSize);
  }, [fetchUsers, refreshVersion]);

  useEffect(() => {
    if (!restoredSelection.current && isDefined(defaultSelected) && usersList) {
      restoredSelection.current = true;
      const selected = usersList.find(({ user }) => user.id === Number(defaultSelected));

      if (selected) selectUser(selected.user, selected.can_reset_password);
    }
  }, [usersList, defaultSelected, selectUser]);

  return (
    <>
      <div className={cn("people-list").toClassName()}>
        <div className={cn("people-list").elem("wrapper").toClassName()}>
          {usersList ? (
            <div className={cn("people-list").elem("users").toClassName()}>
              <div className={cn("people-list").elem("header").toClassName()}>
                <div className={cn("people-list").elem("column").mix("avatar").toClassName()} />
                <div className={cn("people-list").elem("column").mix("email").toClassName()}>Email</div>
                <div className={cn("people-list").elem("column").mix("name").toClassName()}>Name</div>
                {hasRoleColumn && (
                  <div className={cn("people-list").elem("column").mix("role").toClassName()}>Role</div>
                )}
                <div className={cn("people-list").elem("column").mix("last-activity").toClassName()}>Last Activity</div>
              </div>
              <div className={cn("people-list").elem("body").toClassName()}>
                {usersList.map(({ user, role_label, can_reset_password }) => {
                  const active = user.id === selectedUser?.id;

                  return (
                    <div
                      key={`user-${user.id}`}
                      className={cn("people-list").elem("user").mod({ active }).toClassName()}
                      onClick={() => selectUser(user, can_reset_password)}
                    >
                      <div className={cn("people-list").elem("field").mix("avatar").toClassName()}>
                        <CopyableTooltip title={`User ID: ${user.id}`} textForCopy={user.id}>
                          <Avatar user={user} size="large" />
                        </CopyableTooltip>
                      </div>
                      <div className={cn("people-list").elem("field").mix("email").toClassName()}>
                        <button
                          type="button"
                          className="text-left hover:underline"
                          onClick={(event) => {
                            event.stopPropagation();
                            selectUser(user, can_reset_password);
                          }}
                        >
                          {user.email}
                        </button>
                      </div>
                      <div className={cn("people-list").elem("field").mix("name").toClassName()}>
                        {user.first_name} {user.last_name}
                      </div>
                      {hasRoleColumn && (
                        <div className={cn("people-list").elem("field").mix("role").toClassName()}>
                          {role_label ?? "—"}
                        </div>
                      )}
                      <div className={cn("people-list").elem("field").mix("last-activity").toClassName()}>
                        {formatDistance(new Date(user.last_activity), new Date(), { addSuffix: true })}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : !loadFailed ? (
            <div className={cn("people-list").elem("loading").toClassName()}>
              <Spinner size={36} />
            </div>
          ) : null}
          {loadFailed && (
            <div className="flex items-center gap-base p-base" role="alert">
              Couldn’t load members.
              <Button look="outlined" size="small" onClick={() => fetchUsers(currentPage, currentPageSize)}>
                Retry
              </Button>
            </div>
          )}
        </div>
        <Pagination
          page={currentPage}
          urlParamName="page"
          totalItems={totalItems}
          pageSize={currentPageSize}
          pageSizeOptions={[30, 50, 100]}
          onPageLoad={fetchUsers}
          style={{ paddingTop: 16 }}
        />
      </div>
    </>
  );
};
