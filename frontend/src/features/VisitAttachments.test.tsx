import {afterEach, expect, it, vi} from 'vitest';
import {act, cleanup, render, screen, waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import VisitAttachments from './VisitAttachments';

afterEach(() => {cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals();});
const item = {id: 11, filename: 'ölçüm.png', media_type: 'image/png', size_bytes: 12, sha256: 'original'};
const visit = {id: 7, version: 4, can_view_attachments: true, can_upload_attachments: true, attachments: []};
const ok = (value: unknown) => ({ok: true, status: 201, json: async () => value});
function show(value = visit) {
  const onChange = vi.fn(), onBusy = vi.fn();
  const result = render(<VisitAttachments visit={value} disabled={false} onChange={onChange} onBusy={onBusy} />);
  return {...result, onChange, onBusy};
}

it('uploads binary evidence with current visit precondition and preserves existing report data', async () => {
  const result = {...visit, version: 5, notes: 'Mevcut metin', attachments: [item]};
  const fetch = vi.fn(async () => ok(result)); vi.stubGlobal('fetch', fetch);
  const {onChange, onBusy} = show();
  const file = new File(['photo'], 'ölçüm.png', {type: 'image/png'});
  await userEvent.upload(screen.getByLabelText('Fotoğraf veya PDF seçin'), file);
  await userEvent.click(screen.getByRole('button', {name: 'Kanıt dosyasını yükle'}));
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(result));
  expect(fetch.mock.calls[0]).toEqual(['/api/visits/7/attachments?filename=%C3%B6l%C3%A7%C3%BCm.png', expect.objectContaining({
    method: 'POST', body: file, credentials: 'same-origin', headers: expect.objectContaining({'Content-Type': 'image/png', 'If-Match': '"4"'}),
  })]);
  expect(onBusy.mock.calls.map(args => args[0])).toEqual([true, false]);
  expect(screen.getByRole('status')).toHaveTextContent('Kanıt dosyası kaydedildi');
});

it.each([409, 503])('keeps a failed upload selected and the visit unchanged (HTTP %s)', async status => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ok: false, status, json: async () => ({detail: 'Kayıt değişmiş. Listeyi yenileyin.'})})));
  const {onChange} = show(); const file = new File(['photo'], 'x.png', {type: 'image/png'});
  const input = screen.getByLabelText('Fotoğraf veya PDF seçin') as HTMLInputElement;
  await userEvent.upload(input, file);
  await userEvent.click(screen.getByRole('button', {name: 'Kanıt dosyasını yükle'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('Kayıt değişmiş');
  expect(input.files?.[0]).toBe(file); expect(onChange).not.toHaveBeenCalled();
});

it.each(['empty', 'large', 'unsupported'])('rejects invalid selection before sending (%s)', async kind => {
  const fetch = vi.fn(); vi.stubGlobal('fetch', fetch); show();
  const file = new File([kind === 'empty' ? '' : kind === 'large' ? new Uint8Array(8*1024*1024+1) : 'script'], kind === 'unsupported' ? 'x.svg' : 'x.png', {type: kind === 'unsupported' ? 'image/svg+xml' : 'image/png'});
  await userEvent.setup({applyAccept: false}).upload(screen.getByLabelText('Fotoğraf veya PDF seçin'), file);
  await userEvent.click(screen.getByRole('button', {name: 'Kanıt dosyasını yükle'}));
  expect(await screen.findByRole('alert')).toHaveTextContent(kind === 'unsupported' ? 'Yalnızca JPEG' : '8 MiB');
  expect(fetch).not.toHaveBeenCalled();
});

it('requires a selection and enforces ten files', async () => {
  const {unmount} = show();
  await userEvent.click(screen.getByRole('button', {name: 'Kanıt dosyasını yükle'}));
  expect(screen.getByRole('alert')).toHaveTextContent('Bir fotoğraf'); unmount();
  show({...visit, attachments: Array.from({length: 10}, (_, id) => ({...item, id}))} as typeof visit);
  expect(screen.getByLabelText('Fotoğraf veya PDF seçin')).toBeDisabled();
  expect(screen.getByRole('button', {name: 'Kanıt dosyasını yükle'})).toBeDisabled();
});

it('restricts files to granted readers and keeps submitted history read-only', () => {
  const {unmount} = show({...visit, can_view_attachments: false, can_upload_attachments: false, attachments: [item]} as typeof visit);
  expect(screen.getByText(/ekip kanıt erişim izni/)).toBeVisible();
  expect(screen.queryByText('ölçüm.png')).not.toBeInTheDocument(); unmount();
  show({...visit, can_upload_attachments: false, attachments: [item]} as typeof visit);
  expect(screen.getByText('ölçüm.png')).toBeVisible();
  expect(screen.queryByRole('button', {name: 'Kanıt dosyasını yükle'})).not.toBeInTheDocument();
  expect(screen.getByRole('button', {name: 'ölçüm.png indir'})).toBeEnabled();
});

it('fetches an authenticated image preview and revokes the private object URL', async () => {
  const create = vi.fn(() => 'blob:private-preview'), revoke = vi.fn();
  vi.stubGlobal('URL', {createObjectURL: create, revokeObjectURL: revoke});
  const fetch = vi.fn(async () => ({ok: true, blob: async () => new Blob(['image'], {type: 'image/png'})})); vi.stubGlobal('fetch', fetch);
  const {unmount} = show({...visit, can_upload_attachments: false, attachments: [item]} as typeof visit);
  await userEvent.click(screen.getByRole('button', {name: 'ölçüm.png önizle'}));
  expect(await screen.findByRole('img', {name: 'ölçüm.png önizlemesi'})).toHaveAttribute('src', 'blob:private-preview');
  expect(fetch).toHaveBeenCalledWith('/api/visits/7/attachments/11/download', {credentials: 'same-origin'});
  unmount(); expect(revoke).toHaveBeenCalledWith('blob:private-preview');
});

it('downloads a PDF through authentication without embedding a document or public URL', async () => {
  const create = vi.fn(() => 'blob:private-pdf'); vi.stubGlobal('URL', {createObjectURL: create, revokeObjectURL: vi.fn()});
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
  const fetch = vi.fn(async () => ({ok: true, blob: async () => new Blob(['pdf'])})); vi.stubGlobal('fetch', fetch);
  show({...visit, can_upload_attachments: false, attachments: [{...item, filename: 'rapor.pdf', media_type: 'application/pdf'}]} as typeof visit);
  expect(screen.queryByRole('button', {name: /önizle$/})).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole('button', {name: 'rapor.pdf indir'}));
  await waitFor(() => expect(click).toHaveBeenCalled());
  expect((click.mock.instances[0] as HTMLAnchorElement).download).toBe('rapor.pdf');
  expect((click.mock.instances[0] as HTMLAnchorElement).href).toBe('blob:private-pdf');
  expect(document.querySelector('iframe,object,embed')).toBeNull();
});

it('handles denied downloads and refreshes the displayed version without changing text evidence', async () => {
  const fetch = vi.fn(async (url: string) => url.endsWith('/download') ? {ok: false, json: async () => ({detail: 'Kanıt dosyası yetkili kapsamınızda bulunamadı.'})} : ok({...visit, version: 8, notes: 'Korunan metin', attachments: [item]})); vi.stubGlobal('fetch', fetch);
  const {onChange} = show({...visit, attachments: [item]} as typeof visit);
  await userEvent.click(screen.getByRole('button', {name: 'ölçüm.png indir'}));
  expect(await screen.findByRole('alert')).toHaveTextContent('yetkili kapsamınızda');
  await userEvent.click(screen.getByRole('button', {name: 'Dosya listesini yenile'}));
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.objectContaining({version: 8, notes: 'Korunan metin'})));
});

it('does not retain an image URL when a download finishes after the dialog closes', async () => {
  let complete!: (value: unknown) => void;
  vi.stubGlobal('fetch', vi.fn(() => new Promise(resolve => {complete = resolve;})));
  const create = vi.fn(); vi.stubGlobal('URL', {createObjectURL: create, revokeObjectURL: vi.fn()});
  const {unmount} = show({...visit, can_upload_attachments: false, attachments: [item]} as typeof visit);
  await userEvent.click(screen.getByRole('button', {name: 'ölçüm.png önizle'}));
  unmount();
  await act(async () => {complete({ok: true, blob: async () => new Blob(['image'])});});
  expect(create).not.toHaveBeenCalled();
});
