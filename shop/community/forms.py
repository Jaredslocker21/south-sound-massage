from pathlib import Path
from django import forms

from .models import TherapistProfile, CommunityPost, CommunityReply, normalize_postal_code


class ProfileForm(forms.ModelForm):
    remove_photo = forms.BooleanField(required=False, label='Remove current photo')

    class Meta:
        model = TherapistProfile
        fields = ['display_name', 'specialty', 'city', 'postal_code', 'country',
                  'qualifications', 'bio', 'website', 'booking_url', 'photo', 'directory_visible']
        labels = {'display_name': 'Public name or nickname'}
        help_texts = {'display_name': 'Choose the name displayed to the community. Your login name is unchanged.'}
        widgets = {
            'bio': forms.Textarea(attrs={'rows': 4}),
            'photo': forms.FileInput(attrs={'accept': 'image/jpeg,image/png,image/webp'}),
        }

    def clean_postal_code(self):
        value = normalize_postal_code(self.cleaned_data['postal_code'])
        if not value:
            raise forms.ValidationError('Enter your postal code.')
        return value

    def clean_photo(self):
        photo = self.cleaned_data.get('photo')
        if photo and hasattr(photo, 'image'):
            expected = {'.jpg': 'JPEG', '.jpeg': 'JPEG', '.png': 'PNG', '.webp': 'WEBP'}
            if expected.get(Path(photo.name).suffix.lower()) != photo.image.format:
                raise forms.ValidationError('Choose a JPEG, PNG or WebP image with the matching file extension.')
        return photo

    def save(self, commit=True):
        profile = super().save(commit=False)
        if self.cleaned_data['remove_photo'] and 'photo' not in self.changed_data:
            profile.photo = ''
        profile.approved = False
        if commit:
            profile.save()
        return profile


class PostForm(forms.ModelForm):
    class Meta:
        model = CommunityPost
        fields = ['topic', 'title', 'body']
        widgets = {'body': forms.Textarea(attrs={'rows': 4, 'placeholder': 'Share an idea, resource or question with your peers.'})}


class ReplyForm(forms.ModelForm):
    class Meta:
        model = CommunityReply
        fields = ['body']
        labels = {'body': 'Your reply'}
        widgets = {'body': forms.Textarea(attrs={'rows': 3})}
