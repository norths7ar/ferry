import { Flex } from "@radix-ui/themes";
import { useQuery } from "@tanstack/react-query";

import { modelsQuery, providersQuery } from "../../api/queries";
import { ErrorNotice, Loading, WorkSurface } from "../../components/ui";
import { ClientPanel } from "./ClientPanel";
import { availableModels } from "./available-models";
import "./harness.css";

export function ClientsPage() {
  const models = useQuery(modelsQuery);
  const providers = useQuery(providersQuery);
  const available = availableModels(models.data ?? [], providers.data ?? []);

  return (
    <Flex direction="column" gap="5">
      <ErrorNotice error={models.error ?? providers.error} />
      {models.isPending || providers.isPending ? (
        <Loading />
      ) : (
        <WorkSurface className="harness-work-surface">
          <ClientPanel client="codex" models={available} />
          <ClientPanel client="dsh" models={available} />
        </WorkSurface>
      )}
    </Flex>
  );
}
