import { Problem } from '../components/discovery';
import { Meta } from '../components/layout';

export default function Missing() {
  return <><Meta title="Page unavailable" /><Problem status={404} /></>;
}
