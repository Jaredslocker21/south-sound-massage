from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from .models import Supplier, SupplierListing, Product


class SupplierCatalogueTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_superuser('supplier-admin','admin@example.invalid','test-only-password')
        self.staff = User.objects.create_user('local-staff',password='test-only-password',is_staff=True)
        self.staff.user_permissions.add(Permission.objects.get(codename='change_product'))
        self.supplier = Supplier.objects.create(name='Example supplier',reference='EXAMPLE-SE',country='SE')
        self.product = Product.objects.create(name='Existing oil',sku='LOCAL-1',price=99,inventory=4,description='Oil',alt_tag='Oil')
        self.url = reverse('admin:products_supplierlisting_stage_csv')

    def upload(self, row='SKU-1,Oil,20,45.50,500 ml', apply=False):
        data = 'supplier_sku,title,supplier_stock,supplier_cost_sek,package_size\n'+row+'\n'
        return self.client.post(self.url, {'supplier':self.supplier.pk,'catalogue':SimpleUploadedFile('feed.csv',data.encode()),'apply_changes':'on' if apply else ''})

    def test_preview_and_apply_dont_modify_product(self):
        self.client.force_login(self.admin)
        self.assertContains(self.upload(),'Nothing saved')
        self.assertEqual(SupplierListing.objects.count(),0)
        self.assertContains(self.upload(apply=True),'Staged 1 new')
        listing=SupplierListing.objects.get()
        self.assertEqual(listing.supplier_stock,20)
        self.assertContains(self.client.get(reverse('admin:products_supplierlisting_changelist')), 'Stock reported — not activated')
        self.assertIsNone(listing.product)
        self.product.refresh_from_db()
        self.assertEqual(self.product.inventory,4)
        self.assertEqual(self.product.price,99)

    def test_refresh_preserves_mapping_and_store_stock(self):
        listing=SupplierListing.objects.create(supplier=self.supplier,supplier_sku='SKU-1',title='Oil',package_size='500 ml',
                                               product=self.product,reviewed=True)
        self.client.force_login(self.admin)
        self.assertContains(self.upload('SKU-1,Oil,0,0.00,500 ml',True),'refreshed 1')
        listing.refresh_from_db();self.product.refresh_from_db()
        self.assertEqual(listing.product_id,self.product.pk)
        self.assertTrue(listing.reviewed)
        self.assertEqual(listing.supplier_stock,0)
        self.assertEqual(self.product.inventory,4)

    def test_invalid_upload_rejected_without_writes(self):
        self.client.force_login(self.admin)
        self.assertContains(self.upload('SKU-1,Oil,-1,45.00,500 ml',True),'invalid stock')
        self.assertFalse(SupplierListing.objects.exists())

    def test_unauthorized_cannot_import_or_read_supplier_data(self):
        SupplierListing.objects.create(supplier=self.supplier,supplier_sku='PRIVATE-SKU',title='Oil',product=self.product)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code,403)
        self.assertNotContains(self.client.get(reverse('manage_products')), 'PRIVATE-SKU')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('manage_products')), 'PRIVATE-SKU')

    def test_package_details_and_database_defaults(self):
        self.assertIsNone(self.product.units_per_pack)
        self.assertEqual(self.product.package_size,'')
        self.product.package_size='500 ml'
        self.product.save()
        self.assertContains(self.client.get(reverse('product_detail',args=[self.product.pk])),'500 ml')
