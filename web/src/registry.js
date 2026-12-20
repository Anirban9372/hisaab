import { AllocationTable } from "./components/AllocationTable.jsx";
import { ClaimSummary } from "./components/ClaimSummary.jsx";
import { ConfirmCard } from "./components/ConfirmCard.jsx";
import { ReceiptView } from "./components/ReceiptView.jsx";
import { SettlementList } from "./components/SettlementList.jsx";
import { StatusBanner } from "./components/StatusBanner.jsx";

export const REGISTRY = {
  allocation_table: AllocationTable,
  confirm_card: ConfirmCard,
  claim_summary: ClaimSummary,
  settlement_list: SettlementList,
  receipt_view: ReceiptView,
  status_banner: StatusBanner,
};
